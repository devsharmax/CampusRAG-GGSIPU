"""Snapshot-scoped retrieval. Only reviewed evidence is allowed in responses."""

import os
import re
from datetime import date, datetime, timedelta
from threading import RLock
from zoneinfo import ZoneInfo

from retrieval import CONFIG, build_index, tokenize

from .generate import compose
from .models import ENC, RANK, paths
from .store import generation
from .vectors import Vectors, predict, windows

HINDI = {
    "यूएसबीएएस": "usbas",
    "प्रवेश परीक्षा": "entrance exam",
    "बी.टेक": "btech",
    "यूएसएआर": "usar",
    "फीस": "fee",
    "छात्रवृत्ति": "scholarship",
    "छात्रावास": "hostel",
    "परिणाम": "results",
    "तारीख": "date",
    "डेटशीट": "datesheet",
    "अगले सप्ताह": "next week",
    "अगले हफ्ते": "next week",
    "आज": "today",
    "कल": "tomorrow",
    "छुट्टियां": "holidays",
    "छुट्टियाँ": "holidays",
    "छुट्टी": "holiday",
    "दीवाली": "diwali",
    "दिवाली": "diwali",
    "होली": "holi",
    "परीक्षाएं": "exams",
    "परीक्षा": "exam",
    "साक्षात्कार": "interview",
    "इंटरव्यू": "interview",
    "आंतरिक अंक": "internal marks",
    "अंतिम तिथि": "deadline",
    "काउंसलिंग": "counselling",
    "प्रवेश": "admission",
    "वेबिनार": "webinar",
    "बीटेक": "btech",
    "दस्तावेज": "documents",
    "समय": "timing",
}


def rewrite(q):
    q = q.lower()
    q = re.sub(r"\bcontinuous evaluation\b", "internal marks", q)
    q = re.sub(r"\binformation resources centre\b", "library webinar", q)
    q = re.sub(r"\bnational eligibility test\b", "ugcnet", q)
    for hi, en in HINDI.items():
        q = q.replace(hi, " " + en + " ")
    return q.strip()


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
        elif doc.get(k, "").casefold() != str(v).casefold():
            return False
    return True


def rrf(*orders):
    scores = {}
    for order in orders:
        for n, key in enumerate(order, 1):
            scores[key] = scores.get(key, 0) + 1 / (60 + n)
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
                    self.chunks.append((d, j, d["label"] + " — " + piece))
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

    def search(self, q, filters, prior=None, day=None, mode=None, raw=False):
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
        if not (terms or when or prior_doc):
            return []
        eligible = []
        for i, (doc, j, t) in enumerate(self.chunks):
            key = doc["id"]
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

    def ask(self, question, filters, prior=None):
        idx = self.get()
        results = idx.search(question, filters, prior)
        no = {
            "status": "unavailable",
            "sources": [],
            "claims": [],
            "answer": "No verified match in the reviewed collection. Check the official listings.",
            "mode": idx.mode,
        }
        if not results:
            return no
        top, pos = results[0]
        temporal = period(
            rewrite(question), datetime.now(ZoneInfo("Asia/Kolkata")).date()
        )
        if temporal:
            sources = []
            claims = []
            for doc, position in results[:6]:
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
        # Only let the generator choose within the winning reviewed document.
        ranked = [pos] + [i for i in range(len(top["passages"])) if i != pos]
        passages = [top["passages"][i] for i in ranked[:5]]
        chosen, usage = compose(question, [p["summary"] for p in passages])
        keep = sorted({0, *chosen})
        # A question naming a specific paper must include the row with that code.
        codes = {
            t for t in tokenize(question) if re.fullmatch(r"(?:[a-z]{2,})?\d{3}", t)
        }
        for i, p in enumerate(passages):
            if codes.intersection(tokenize(p["summary"])):
                keep = sorted({*keep, i})
        if (
            len(passages) <= 2
            and not codes
            and (usage["engine"] == "extractive" or top.get("passage_terms"))
        ):
            keep = list(range(len(passages)))
        query_terms = set(tokenize(question))
        selectors = top.get("passage_terms", {})
        matched = [
            i
            for i, p in enumerate(passages)
            if query_terms.intersection(selectors.get(str(p["page"]), []))
        ]
        if matched:
            keep = matched
        claims = [
            dict(
                text=passages[i]["summary"],
                source_id=top["id"],
                page=passages[i]["page"],
                url=top["url"] + "#page=" + str(passages[i]["page"]),
            )
            for i in keep
        ]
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
            "answer": "\n".join(p["text"] for p in claims),
            "mode": idx.mode,
            "usage": usage,
            "version": idx.version,
        }
