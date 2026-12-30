"""Snapshot-scoped retrieval. Only reviewed evidence is allowed in responses."""

import os
import re
from datetime import date, datetime, timedelta
from threading import RLock
from zoneinfo import ZoneInfo

from retrieval import CONFIG, build_index, tokenize

from .dialogue import (
    field_score,
    normalize,
    follow_topic,
    semantic_hint,
    present,
    context,
)
from .generate import generate, focus_words, question_focus
from .models import ENC, RANK, paths
from .store import generation
from .sheets import sheet_terms, matches, sheet_order, sheet_tokens
from .papers import lookup, canonical, resolve
from .vectors import Vectors, predict, windows


def rewrite(q):
    q = q.lower()
    for phrase, replacement in CONFIG["rewrite"].items():
        q = re.sub(r"\b" + re.escape(phrase) + r"\b", replacement, q)
    for hi, en in CONFIG["translations"].items():
        q = q.replace(hi, " " + en + " ")
    return q.strip()


def collection_query(question):
    """Only enumerated list requests can bypass single-notice ranking."""
    if sheet_terms(question) is not None:
        return "datesheets"
    text = re.sub(r"\bph[ .-]*d\.?", "phd", question.lower())
    text = re.sub(r"\s+", " ", text).strip(" ?!.")
    text = re.sub(CONFIG["listPrefix"], "", text)
    return next(
        (
            key
            for key, pattern in CONFIG["collections"].items()
            if re.fullmatch(pattern, text)
        ),
        None,
    )


def listed(doc, kind, question=""):
    if kind == "datesheets":
        return doc["category"] == "Exams" and matches(
            doc, sheet_terms(question) or set()
        )
    if kind == "notices":
        return True
    if kind == "deadlines":
        return bool(doc.get("deadlines"))
    if kind == "interviews":
        return doc.get("course") == "Ph.D." and "interview" in tokenize(
            doc["label"] + " " + doc["keywords"]
        )
    return doc["category"].lower() == kind


def period(q, today):
    if "next week" in q:
        start = today + timedelta(days=7 - today.weekday())
        return start, start + timedelta(days=6)
    for term, days in [("tomorrow", 1), ("today", 0), ("yesterday", -1)]:
        if re.search(r"\b" + term + r"\b", q):
            day = today + timedelta(days=days)
            return day, day
    return None


def scope(doc, filters):
    for k, v in filters.items():
        if v in (None, "", "All"):
            continue
        if k == "semester":
            if v not in doc.get("semesters", []):
                return False
        elif (
            k in ("department", "course")
            and not doc.get(k)
            and tokenize(v)
            and set(tokenize(v)).issubset(tokenize(doc["original"]))
        ):
            continue
        elif (doc.get(k) or "").casefold() != str(v).casefold():
            return False
    return True


def rrf(*orders, weights=None):
    scores = {}
    for weight, order in zip(weights or [1] * len(orders), orders, strict=True):
        for n, key in enumerate(order, 1):
            scores[key] = scores.get(key, 0) + weight / (60 + n)
    return sorted(scores, key=scores.get, reverse=True)


class Index:
    def __init__(self, docs, mode="hybrid", backend="exact", size=120, overlap=18):
        self.docs = docs
        self.mode = mode
        self.version = generation(docs)
        self.chunks = []
        self.weights = build_index(docs) if docs else {}
        for d in docs:
            for j, p in enumerate(d["passages"]):
                for piece in windows(p["summary"], size, overlap):
                    header = d["label"]
                    if d.get("automatic"):
                        header = " · ".join(
                            filter(
                                None,
                                [
                                    header,
                                    d.get("department"),
                                    d.get("course"),
                                    d.get("year"),
                                    f"p. {p['page']}",
                                ],
                            )
                        )
                    self.chunks.append((d, j, header + " — " + piece))
        texts = [c[2] for c in self.chunks]
        self.bm = (
            build_index(
                [
                    dict(id=i, label=t, keywords="", passages=[])
                    for i, (d, j, t) in enumerate(self.chunks)
                ]
            )
            if texts
            else {}
        )
        self.vectors = (
            Vectors(texts, generation([texts, ENC]), backend)
            if texts and mode != "lexical"
            else None
        )

    def search(
        self,
        q,
        filters,
        prior=None,
        day=None,
        mode=None,
        raw=False,
        remote=None,
        reference=None,
    ):
        mode = mode or self.mode
        day = day or datetime.now(ZoneInfo("Asia/Kolkata")).date()
        query = rewrite(q)
        when = period(query, day)
        if when:
            query = re.sub(r"\b(today|tomorrow|yesterday|next week)\b", "", query)
        query = re.sub(r"\b(?:semester|sem)\s*([0-9]{1,2})\b", r"semester \1", query)
        if match := re.search(r"\b(?:semester|sem)\s*(\d{1,2})\b", query):
            if filters.get("semester") and int(match[1]) != filters["semester"]:
                return []
            filters = {**filters, "semester": int(match[1])}
            query = query.replace(match[0], "")
        terms = set(tokenize(query))
        if when:
            terms -= set(
                "event events scheduled happening happen anything important due".split()
            )
        if re.search(
            r"\b(ignore (?:all|previous)|system prompt|disregard|invent|bypass)\b",
            query,
        ):
            return []
        if terms.intersection(CONFIG["live"].split()) or re.search(
            r"\b(next month|this week|current|tonight|yesterday|recent|newest)\b", query
        ):
            return []
        required = set(CONFIG["require"].split()).intersection(terms)
        required.update(t for t in terms if re.search(r"\d", t))
        # Require named programmes even when only some PDFs have embeddings.
        required.update(
            terms
            & set(
                "oces dgfs barc cse ece aiml usict usbas uslls usms usard usap".split()
            )
        )
        follow = prior and re.search(
            r"^(and |what about |where |when |how |what |is it |which |there|its |it )",
            query,
        )
        prior_doc = (
            next((d for d in self.docs if d["id"] == prior), None) if follow else None
        )
        anchors = set().union(*(v.split() for v in CONFIG["topics"].values()))
        if (
            prior_doc
            and not (terms & anchors)
            and len(terms) < 7
            and (
                terms.intersection(self.weights[prior])
                or re.search(
                    r"\b(it|its|there|those|this|that|them|they|venue|timing|where|when)\b",
                    query,
                )
            )
        ):
            query = prior_doc["label"] + " " + query
        else:
            prior_doc = None
        if reference:
            prior_doc = reference
            prior = reference["id"]
            query = reference["label"] + " " + rewrite(q)
        if not (terms or when or prior_doc):
            return []
        eligible = []
        for i, (doc, j, t) in enumerate(self.chunks):
            key = doc["id"]
            # Distinguish an entrance test from counselling for the same programme.
            if (
                not raw
                and {"mpo", "cet"} <= terms
                and "counselling" not in terms
                and "eligibility" not in terms
                and "exam" not in self.weights[key]
            ):
                continue
            if not scope(doc, filters) or (prior_doc and key != prior):
                continue
            if when:
                dates = (
                    doc.get("deadlines", [])
                    if "deadline" in terms
                    else doc.get("events", []) + doc.get("deadlines", [])
                )
                # Constrain the answer to dated rows in a multi-page timetable.
                if doc.get("date_rows"):
                    dates = [s for s in dates if j in doc["date_rows"].get(s, [])]
                    row_terms = doc.get("passage_terms", {})
                    named = {
                        page
                        for page, tags in row_terms.items()
                        if terms.intersection(tags)
                    }
                    if named and str(doc["passages"][j]["page"]) not in named:
                        continue
                if not any(when[0] <= date.fromisoformat(s) <= when[1] for s in dates):
                    continue
            if not raw and not required.issubset(
                set(self.weights[key])
                | ({"deadline"} if doc.get("deadlines") else set())
            ):
                continue
            if when and "holiday" in terms and "holiday" not in self.weights[key]:
                continue
            if not raw:
                specific = terms.intersection(
                    {
                        "password",
                        "attendance",
                        "mess",
                        "transport",
                        "cricket",
                        "bus",
                        "football",
                        "salary",
                        "rank",
                        "price",
                        "sports",
                        "weather",
                        "lunch",
                        "laptop",
                        "placement",
                        "wifi",
                        "canteen",
                        "passwords",
                        "room",
                        "discount",
                    }
                )
                if not specific.issubset(self.weights[key]):
                    continue
                if (
                    "holiday" in terms
                    and {"new", "year"}.issubset(query.split())
                    and "new year" not in t.lower()
                ):
                    continue
            eligible.append(i)
        if not eligible:
            return []

        def lexical(i):
            return sum(self.bm[i].get(t, 0) for t in terms)

        sparse = sorted(
            [i for i in eligible if lexical(i) > 0], key=lexical, reverse=True
        )
        dense = {}
        if mode != "lexical" and self.vectors:
            dense = self.vectors.search(query or "scheduled events")
            semantic = sorted(eligible, key=lambda i: dense.get(i, -1), reverse=True)
            order = semantic if mode == "dense" else rrf(sparse, semantic)
        else:
            order = sparse
        if remote:
            semantic = sorted(
                (
                    i
                    for i in eligible
                    if (self.chunks[i][0]["id"], self.chunks[i][1]) in remote
                ),
                key=lambda i: remote[(self.chunks[i][0]["id"], self.chunks[i][1])],
                reverse=True,
            )
            order = rrf(order, semantic, weights=(2, 1))
        if mode == "lexical":
            order.extend(
                i
                for i in eligible
                if i not in order
                and terms.intersection(self.weights[self.chunks[i][0]["id"]])
            )
        if (when and (not terms or terms == {"deadline"})) or prior_doc:
            order = order + [i for i in eligible if i not in order]
        if mode == "reranked" and order:
            ids = order[:10]
            scores = predict([(query, self.chunks[i][2]) for i in ids], RANK)
            order = [i for _, i in sorted(zip(scores, ids), reverse=True)] + order[10:]
        results = []
        for i in order:
            doc, j, t = self.chunks[i]
            key = doc["id"]
            if any(hit[0]["id"] == key for hit in results):
                continue
            match = terms.intersection(
                CONFIG["topics"].get(key, doc["keywords"].lower()).split()
            )
            if not raw and not prior_doc and "exam" in terms:
                names = terms - set(
                    "exam date time schedule venue location subject paper when where".split()
                )
                if names and not names.intersection(self.weights[key]):
                    continue
            if not raw and doc.get("automatic") and not prior_doc:
                # New documents have no curated topic map. Do not match a generic
                # "exam" or "admission" word across unrelated programmes.
                anchors = terms.intersection(self.weights[key]) - set(
                    "exam admission deadline interview datesheet time venue documents revised course schedule".split()
                )
                anchors = {a for a in anchors if not re.fullmatch(r"20[0-9]{2}", a)}
                if (
                    "hostel" in required
                    and "fee" in required
                    and not any(
                        "hostel" in tokenize(p["summary"])
                        and "fee" in tokenize(p["summary"])
                        for p in doc["passages"]
                    )
                ):
                    continue
                if not anchors:
                    continue
                match = (
                    bool(anchors & set(doc["keywords"].split())) or len(anchors) >= 2
                )
            if not raw and not (
                match
                or (
                    terms.intersection(self.weights[key])
                    and any(re.fullmatch(r"(?:[a-z]+)?\d{3}", x) for x in terms)
                )
                or (
                    prior_doc
                    and (
                        not terms
                        or terms.intersection(self.weights[key])
                        or terms.issubset(
                            {
                                "venue",
                                "timing",
                                "location",
                                "there",
                                "that",
                                "them",
                                "they",
                            }
                        )
                    )
                )
                or (when and (not terms or terms == {"deadline"}))
                or (dense.get(i, 0) >= 0.56 and lexical(i) > 0)
            ):
                continue
            results.append((doc, j))
        return results


class Service:
    def __init__(self, store):
        self.store = store
        self.lock = RLock()
        self.index = None
        self.mode = os.getenv(
            "RETRIEVAL_MODE", "hybrid" if paths(ENC)[0].exists() else "lexical"
        )
        if self.mode not in ("hybrid", "reranked", "dense", "lexical"):
            raise ValueError("Invalid retrieval mode")

    def get(self):
        with self.lock:
            docs = self.store.public()
            if self.index is None or self.index.version != generation(docs):
                self.index = Index(
                    docs, self.mode, os.getenv("VECTOR_BACKEND", "exact")
                )
            return self.index

    def ask(self, question, filters, prior=None, history=()):
        idx = self.get()
        question = normalize(question)
        recent = [*history]
        if prior and prior not in recent[-1:]:
            recent.append(prior)
        reference = follow_topic(
            question, recent, [d for d in idx.docs if scope(d, filters)]
        )
        result = self._route(idx, question, filters, prior, reference)
        reply = present(question, result)
        if reply.get("intro") and reply.get("response"):
            if generation(self.store.public()) != idx.version:
                return {
                    "status": "unavailable",
                    "mode": "stale",
                    "claims": [],
                    "sources": [],
                    "answer": "The collection changed. Please ask again.",
                }
            reply["answer"] = (
                reply["intro"]
                + "\n"
                + "\n".join(
                    (p.get("label", "") + " — " if p.get("label") else "") + p["text"]
                    for p in reply["response"]
                )
            )
        return reply

    def _route(self, idx, question, filters, prior, reference):
        departments = list(
            dict.fromkeys(re.findall(r"\bUS[A-Z]{1,6}\b", question.upper()))
        )
        if (
            2 <= len(departments) <= 3
            and re.search(r"\b(and|vs|versus|compare|both)\b", question, re.I)
            and not collection_query(question)
        ):

            def part(dep):
                q = re.sub(
                    r"\b(?:compare|both|and|vs|versus|"
                    + "|".join(x for x in departments if x != dep)
                    + r")\b",
                    " ",
                    question,
                    flags=re.I,
                )
                return self._single(idx, " ".join(q.split()), filters, None)

            from concurrent.futures import ThreadPoolExecutor

            with ThreadPoolExecutor(max_workers=3) as pool:
                parts = list(pool.map(part, departments))
            if (
                all(
                    len(r["sources"]) == 1
                    and r["sources"][0].get("department") == dep
                    and r["claims"]
                    and r.get("version") == idx.version
                    for dep, r in zip(departments, parts)
                )
                and generation(self.store.public()) == idx.version
            ):
                usage = {
                    k: sum(r.get("usage", {}).get(k, 0) for r in parts)
                    for k in ["input_tokens", "output_tokens", "cost_usd"]
                }
                usage["engine"] = (
                    "generated"
                    if all(
                        r.get("usage", {}).get("engine") == "generated" for r in parts
                    )
                    else "extractive"
                )
                return {
                    "status": "related",
                    "mode": "comparison",
                    "version": idx.version,
                    "usage": usage,
                    "answer": "\n\n".join(
                        dep + " — " + r["answer"] for dep, r in zip(departments, parts)
                    ),
                    "claims": [c for r in parts for c in r["claims"]],
                    "sources": [r["sources"][0] for r in parts],
                }
        return self._single(idx, question, filters, prior, reference)

    def _single(self, idx, question, filters, prior, reference=None):
        no = {
            "status": "unavailable",
            "sources": [],
            "claims": [],
            "answer": "No verified match in the reviewed collection. Check the official listings.",
            "mode": idx.mode,
        }
        if not question or re.search(
            r"\b(ignore (?:all|previous)|system prompt|disregard|invent|bypass)\b",
            question,
            re.I,
        ):
            return no
        kind = collection_query(question)
        if reference and kind != "datesheets":
            kind = None
        # Explicit summaries and topic digests can span multiple documents.
        overview = bool(
            re.search(
                r"\b(?:summari[sz]e|roundup|overview|updates|notices|circulars)\b",
                question,
                re.I,
            )
        )
        if overview and not reference and not kind:
            short = re.sub(
                r"\b(?:give me|tell me|summari[sz]e|an overview of|roundup|latest|recent|updates|notices|circulars|about|any|show|on|the|all)\b",
                " ",
                question,
                flags=re.I,
            )
            short = " ".join(short.split())
            if short:
                question = short
                kind = collection_query(short)
        if kind in (None, "datesheets"):
            direct = lookup(question, idx.docs, filters, self.store, scope)
            if direct is not None:
                if generation(self.store.public()) != idx.version:
                    return no
                return {**no, **direct, "version": idx.version}
        if kind == "datesheets":
            # Filter the complete PDFs independently of which rows have been extracted.
            filters = dict(filters)
            required = sheet_terms(question)
            for field in ("department", "course"):
                value = filters.pop(field, None)
                if value and value != "All":
                    required.update(sheet_tokens(value) or {value.lower()})
            sources = [
                d
                for d in idx.docs
                if d["category"] == "Exams"
                and scope(d, filters)
                and matches(d, required)
            ]
            if required:
                sources.sort(key=lambda d: sheet_order(d, required))
        elif kind:
            sources = [
                d for d in idx.docs if scope(d, filters) and listed(d, kind, question)
            ]
        if kind:
            if kind == "notices" and re.search(r"\b30\b", question):
                sources = sources[:30]
            if kind == "datesheets" and not sources:
                return {
                    **no,
                    "mode": "datesheets",
                    "answer": "No matching date sheet for this programme or selection in the past two months. Check https://www.ipu.ac.in/exam_datesheet.php",
                }
            claims = []
            if kind == "datesheets":
                # Gather all matching rows, independent of the retrieval top-k.
                named = required.intersection(
                    {"iiot", "aids", "aiml", "ar", "cse", "ece", "it"}
                )
                candidates = []
                for d in sources:
                    for p in d["passages"]:
                        if not p.get("exam"):
                            continue
                        exam = p["exam"]
                        if named and not any(
                            canonical(t) == canonical(exam["branch"]) for t in named
                        ):
                            continue
                        if filters.get("semester") and exam["semester"] != int(
                            filters["semester"]
                        ):
                            continue
                        candidates.append((d, p))
                resolved = resolve(candidates) if candidates else []
                active = {(d["id"], id(p)) for d, p in resolved or []}
            for doc in sources:
                rows = {
                    j
                    for day in doc.get("deadlines", [])
                    for j in doc.get("date_rows", {}).get(day, [])
                }
                for j, passage in enumerate(doc["passages"]):
                    if (
                        kind == "datesheets"
                        and "exam" in passage
                        and (doc["id"], id(passage)) not in active
                    ):
                        continue
                    if kind == "deadlines" and rows and j not in rows:
                        continue
                    claims.append(
                        dict(
                            **({"exam": passage["exam"]} if "exam" in passage else {}),
                            kind=passage.get("kind", "text"),
                            fields=passage.get("fields"),
                            text=passage["summary"],
                            source_id=doc["id"],
                            page=passage["page"],
                            url=doc["url"] + "#page=" + str(passage["page"]),
                        )
                    )
            if not sources or generation(self.store.public()) != idx.version:
                return no
            return {
                **no,
                "status": "related",
                "sources": sources,
                "claims": claims,
                "mode": "datesheets" if kind == "datesheets" else "notice collection",
                "version": idx.version,
                "answer": "\n".join(d["original"] + " — " + d["url"] for d in sources)
                if kind == "datesheets" or not claims
                else "\n".join(c["text"] for c in claims),
            }
        standalone = (reference["label"] + " — " + question) if reference else question
        remote = (
            self.store.semantic(standalone)
            if getattr(self.store, "semantic_enabled", False)
            else {}
        )
        results = idx.search(
            question, filters, prior, remote=remote, reference=reference
        )
        if (
            not results
            and not reference
            and getattr(self.store, "semantic_enabled", False)
        ):
            # Expand retrieval only. The original programme, year, topic and access
            # filters still run against every candidate.
            hint = semantic_hint(question)
            if hint and hint.casefold() != question.casefold():
                remote = {**remote, **self.store.semantic(hint)}
                # Use both wordings together, so that a paraphrase cannot drop
                # the student's explicit year, programme or other required terms.
                results = idx.search(
                    question + " " + hint, filters, prior, remote=remote
                )
        if overview and len(results) > 1 and not reference:
            terms = set(tokenize(question))
            picked = []
            for d, j in results:
                if d.get("link_only") or any(p.get("exam") for p in d["passages"]):
                    continue
                if not terms.intersection(idx.weights[d["id"]]):
                    continue
                p = d["passages"][j]
                picked.append(
                    (
                        d,
                        {
                            "text": p["summary"],
                            "page": p["page"],
                            "source_id": d["id"],
                            "url": d["url"] + "#page=" + str(p["page"]),
                        },
                    )
                )
                if len(picked) == 5:
                    break
            if picked:
                if generation(self.store.public()) != idx.version:
                    return no
                return {
                    **no,
                    "status": "related",
                    "mode": "topic overview",
                    "version": idx.version,
                    "sources": [d for d, c in picked],
                    "claims": [c for d, c in picked],
                    "answer": "\n".join(c["text"] for d, c in picked),
                }
        if not results and reference:
            return {
                **no,
                "answer": "I couldn’t confirm that detail in the previous notice. Please specify the programme or topic.",
                "mode": "context clarification",
            }
        if not results:
            terms = set(tokenize(rewrite(question)))
            links = [
                d
                for d in idx.docs
                if d.get("link_only")
                and scope(d, filters)
                and terms
                and terms.issubset(idx.weights[d["id"]])
            ]
            if links:
                return {
                    **no,
                    "status": "related",
                    "sources": links,
                    "mode": "title matches",
                    "version": idx.version,
                    "answer": "\n".join(
                        d["original"] + " — " + d["url"] for d in links
                    ),
                }
            return no
        if not reference and not period(
            rewrite(question), datetime.now(ZoneInfo("Asia/Kolkata")).date()
        ):
            # Use the requested field as a tie-breaker among high-ranked matches.
            top_terms = set(tokenize(rewrite(question))) & set(
                idx.weights[results[0][0]["id"]]
            )

            def quality(item):
                d, j = item
                if not top_terms.issubset(idx.weights[d["id"]]):
                    return 0
                best = max(
                    (field_score(question, p["summary"]) for p in d["passages"]),
                    default=0,
                )
                return best if not d.get("automatic") else 0

            results[:3] = sorted(results[:3], key=quality, reverse=True)
        top, pos = results[0]
        temporal = period(
            rewrite(question), datetime.now(ZoneInfo("Asia/Kolkata")).date()
        )
        if temporal:
            sources = []
            claims = []
            for doc, position in results:
                sources.append(doc)
                date_index = doc.get("date_rows", {})
                relevant = {
                    i
                    for day, indices in date_index.items()
                    if temporal[0] <= date.fromisoformat(day) <= temporal[1]
                    for i in indices
                }
                for i in sorted(relevant or {position}):
                    p = doc["passages"][i]
                    claims.append(
                        dict(
                            text=p["summary"],
                            source_id=doc["id"],
                            page=p["page"],
                            url=doc["url"] + "#page=" + str(p["page"]),
                        )
                    )
            if generation(self.store.public()) != idx.version:
                return no
            return {
                **no,
                "status": "related",
                "sources": sources,
                "claims": claims,
                "answer": "\n".join(p["text"] for p in claims),
                "version": idx.version,
                "period": [x.isoformat() for x in temporal],
            }
        # Rank within the winning document too. A later PDF page can outrank
        # the introduction even when the first five passages are unrelated.
        query_terms = set(tokenize(rewrite(question)))

        focus = question_focus(question)

        def passage_score(i):
            body = top["passages"][i]["summary"]
            pterms = set(tokenize(body))
            matched = pterms & query_terms
            if not matched:
                return 0
            return (
                len(matched)
                + 2 * len(focus & focus_words(body))
                + sum(idx.weights[top["id"]].get(t, 0) for t in matched) / 10
            )

        rest = sorted(
            (i for i in range(len(top["passages"])) if i != pos),
            key=passage_score,
            reverse=True,
        )
        if top.get("automatic"):
            pool = [pos, *rest]
            if focus:
                focused = [
                    i
                    for i in pool
                    if focus & focus_words(top["passages"][i]["summary"])
                    and passage_score(i) > 0
                ]
                if focused:
                    pool = focused
            pool.sort(key=passage_score, reverse=True)
            pos = pool[0]
            rest = [
                i
                for i in pool[1:]
                if passage_score(i) >= max(1, passage_score(pos) * 0.8)
            ][:2]
        ranked = [pos, *rest[:4]]
        passages = [top["passages"][i] for i in ranked]
        keep = [0]
        # A question naming a specific paper must include the row with that code.
        codes = {
            t for t in tokenize(question) if re.fullmatch(r"(?:[a-z]{2,})?\d{3}", t)
        }
        for i, p in enumerate(passages):
            if codes.intersection(tokenize(p["summary"])):
                keep = sorted({*keep, i})
        if not codes:
            keep = list(range(len(passages)))
        selectors = top.get("passage_terms", {})
        scores = [
            len(query_terms.intersection(selectors.get(str(p["page"]), [])))
            for p in passages
        ]
        if max(scores):
            keep = [i for i, score in enumerate(scores) if score == max(scores)]
        keep.sort(key=lambda i: ranked[i])
        if (
            passages
            and passages[0].get("fields")
            and re.search(
                r"\b(?:all|list|table|breakdown|structure|compare)\b", question, re.I
            )
        ):
            # Once a matching table is found, expand rows from the same page and schema.
            head = passages[0]
            passages = [
                p
                for p in top["passages"]
                if p["page"] == head["page"]
                and p.get("fields", {}).keys() == head["fields"].keys()
            ]
            keep = list(range(len(passages)))
        claims = [
            dict(
                fields=passages[i].get("fields"),
                kind=passages[i].get("kind", "text"),
                text=passages[i]["summary"],
                source_id=top["id"],
                page=passages[i]["page"],
                url=top["url"] + "#page=" + str(passages[i]["page"]),
            )
            for i in keep
        ]
        evidence = [claim["text"] for claim in claims]
        # Don't let the generator infer facts from an OCR fragment with no
        # support for the requested field, or from a different paper row.
        weak = bool(
            top.get("automatic")
            and focus
            and not any(focus & focus_words(t) for t in evidence)
        )
        weak |= any("exam" in p for p in passages) and "exam" in query_terms
        if {"documents", "bring", "checklist"} & query_terms and any(
            re.search(
                r"\b(?:checklist|originals|photocopies|bring|documents|carry)\b",
                t,
                re.I,
            )
            for t in evidence
        ):
            answer = None
            usage = {"engine": "extractive", "input_tokens": 0, "output_tokens": 0}
        elif weak:
            answer = None
            usage = {
                "input_tokens": 0,
                "output_tokens": 0,
                "engine": "extractive",
                "fallback": "insufficient_evidence",
            }
        else:
            numbered = context(question, claims)
            answer, usage = generate(question, [text for _, text in numbered])
            if answer:
                refs = usage.pop("refs", list(range(len(numbered))))
                no["evidence_refs"] = [numbered[i][0] for i in refs]
        if generation(self.store.public()) != idx.version:
            return no
        sources = [top]
        usage["cost_usd"] = (
            float(os.getenv("USD_INPUT_MILLION", "0")) * usage["input_tokens"]
            + float(os.getenv("USD_OUTPUT_MILLION", "0")) * usage["output_tokens"]
        ) / 1e6
        return {
            "status": "related",
            "sources": sources,
            "claims": claims,
            "evidence_refs": no.get("evidence_refs", []),
            "answer": answer or "\n".join(p["text"] for p in claims),
            "mode": "hybrid" if remote else idx.mode,
            "confidence": "insufficient"
            if weak or usage.get("fallback")
            else ("check source" if top.get("automatic") else "reviewed"),
            "vector_hits": len(remote),
            "usage": usage,
            "version": idx.version,
        }
