"""Match complete paper identities before ranking general notice text."""

import re
from collections import defaultdict
from datetime import date

import httpx
import yaml

from retrieval import DATA, tokenize

from .sheets import sheet_terms

MAP = yaml.safe_load((DATA / "aliases.yaml").read_text(encoding="utf-8"))


def clean(text):
    text = re.sub(r"[()]", " ", text.lower())
    text = re.sub(r"\b([a-z]{2,6})[ -]+(\d{3}[a-z]?)\b", r"\1\2", text)
    return " ".join(re.findall(r"[a-z0-9]+", text.replace("&", " ")))


ALIASES = {
    clean(word): clean(name)
    for section in MAP.values()
    for name, aliases in section.items()
    for word in [name, *aliases]
}
PATTERN = re.compile(
    r"\b(?:" + "|".join(map(re.escape, sorted(ALIASES, key=len, reverse=True))) + r")\b"
)


def canonical(text):
    return PATTERN.sub(lambda m: ALIASES[m[0]], clean(text))


def contains(text, name):
    return bool(name and f" {name} " in f" {text} ")


def printable(day):
    return date.fromisoformat(day).strftime("%d %B %Y").lstrip("0")


def batch_years(batch):
    years = set(re.findall(r"20\d\d", batch))
    if len(years) == 2 and re.search("–|-| to ", batch):
        years.update(str(y) for y in range(int(min(years)), int(max(years)) + 1))
    return years


def resolve(rows):
    """A revision must name the old date for exactly the same audience."""
    groups = defaultdict(list)
    for doc, p in rows:
        e = p["exam"]
        key = (
            doc.get("department"),
            doc.get("course"),
            doc.get("year"),
            e["semester"],
            canonical(e["branch"]),
            e["batch"],
            clean(e["code"]),
            canonical(e["subject"]),
        )
        groups[key].append((doc, p))
    # A revision may cover a range while an OCR row covers a single batch.
    # Never return two different slots for an overlapping audience.
    for key, items in groups.items():
        for other, peers in groups.items():
            if (
                key == other
                or key[:2] != other[:2]
                or key[3:5] != other[3:5]
                or key[6:] != other[6:]
            ):
                continue
            if key[2] and other[2] and key[2] != other[2]:
                continue
            if not batch_years(key[5]).intersection(batch_years(other[5])):
                continue
            if any(
                (a["exam"]["date"], a["exam"]["time"])
                != (b["exam"]["date"], b["exam"]["time"])
                for _, a in items
                for _, b in peers
            ):
                return None
    active = []
    for key, items in groups.items():
        remaining = []
        for d, p in items:
            e = p["exam"]
            if (
                key[1]
                and key[2]
                and any(
                    new.get("uploaded", "") >= d.get("uploaded", "")
                    and q["exam"].get("previous_date") == e["date"]
                    and q["exam"]["date"] != e["date"]
                    and not new.get("automatic")
                    for new, q in items
                )
            ):
                continue
            remaining.append((d, p))
        if len({(p["exam"]["date"], p["exam"]["time"]) for _, p in remaining}) != 1:
            return None
        active.append(
            max(
                remaining,
                key=lambda item: (
                    not item[0].get("automatic"),
                    item[0].get("uploaded", ""),
                ),
            )
        )
    return sorted(active, key=lambda r: r[1]["exam"]["date"])


def single_edit(a, b):
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    if len(a) != len(b):
        return any(a == b[:i] + b[i + 1 :] for i in range(len(b)))
    mismatch = [i for i in range(len(a)) if a[i] != b[i]]
    if len(mismatch) == 1:
        return True
    return (
        len(mismatch) == 2
        and mismatch[1] == mismatch[0] + 1
        and a[mismatch[0] : mismatch[1] + 1] == b[mismatch[0] : mismatch[1] + 1][::-1]
    )


def normalize_subject(q, papers):
    """Only repair one long word in an otherwise exact, unique subject."""
    subjects = {canonical(p["exam"]["subject"]) for _, p in papers}
    if any(contains(q, name) for name in subjects):
        return q
    subjects |= {key for key, target in ALIASES.items() if target in subjects}
    tokens = q.split()
    repairs = set()
    for subject in subjects:
        parts = subject.split()
        if len(parts) < 2:
            continue
        for i in range(len(tokens) - len(parts) + 1):
            different = [(x, y) for x, y in zip(tokens[i:], parts) if x != y]
            if len(different) != 1:
                continue
            x, y = different[0]
            if (
                min(len(x), len(y)) >= 5
                and x.isalpha()
                and y.isalpha()
                and single_edit(x, y)
            ):
                repairs.add(
                    " ".join(
                        tokens[:i]
                        + canonical(subject).split()
                        + tokens[i + len(parts) :]
                    )
                )
    return repairs.pop() if len(repairs) == 1 else q


def lookup(question, docs, filters, store, scope):
    q = canonical(question)
    if re.search(r"\b(ignore|invent|bypass|prompt|disregard)\b", q):
        return None
    papers = [(d, p) for d in docs for p in d["passages"] if p.get("exam")]
    if not papers:
        return None
    q = normalize_subject(q, papers)
    q = re.sub(r"\bkab (?:hai|h)\b", "", q)
    sem = re.search(
        r"\b(?:sem(?:ester)?\s*(10|[1-9])|(10|[1-9])(?:st|nd|rd|th)?\s*sem(?:ester)?)\b",
        q,
    )
    semester = int(sem[1] or sem[2]) if sem else None
    terms = set(tokenize(q))
    is_sheet = sheet_terms(question) is not None
    specific = False
    rows = []
    for d, p in papers:
        e = p["exam"]
        subject = canonical(e["subject"])
        code = clean(e["code"])
        named = contains(q, subject) or contains(q, code)
        specific |= named
        if not named and not (
            is_sheet and (semester or filters.get("semester") or "batch" in terms)
        ):
            continue
        if not scope(d, filters) or any(
            s and e["semester"] != int(s) for s in (semester, filters.get("semester"))
        ):
            continue
        if "regular" in terms and "reappear" in e["batch"].lower():
            continue
        if "reappear" in terms and "reappear" not in e["batch"].lower():
            continue
        context = " ".join(
            [d.get("course") or "", d.get("department") or "", e["branch"]]
        )
        allowed = (
            set(tokenize(canonical(context)))
            | set(tokenize(subject))
            | set(tokenize(code))
            | batch_years(e["batch"])
        )
        ignored = set(
            "exam date time timing scheduled held subject code day schedule datesheet sem semester batch theory regular reappear revised postponed rescheduled original previously moved please tell give show list all latest paper papers new old been changed".split()
        )
        if semester:
            ignored.update(
                [
                    str(semester),
                    str(semester) + "th",
                    str(semester) + "st",
                    str(semester) + "nd",
                    str(semester) + "rd",
                ]
            )
        if terms - ignored - allowed:
            continue
        rows.append((d, p))
    if not rows:
        known = any(contains(q, canonical(s)) for s in MAP["subjects"])
        if specific or known:
            return {
                "answer": "I couldn’t confirm that paper for this selection. Check the programme, semester or batch, or enter the paper code.",
                "mode": "paper clarification",
                "confidence": "insufficient",
            }
        # A school name alone must not turn a failed subject lookup into a date.
        if (
            "exam" in terms
            and re.search(r"\bwhen\b", q)
            and any(
                contains(q, canonical(d.get("department") or "")) for d, _ in papers
            )
        ):
            if len(terms - {"exam", "date", "time", "paper", "scheduled", "held"}) >= 3:
                return {
                    "answer": "I couldn’t verify this subject for that school. Try the paper code or check the official datesheet.",
                    "mode": "paper clarification",
                    "confidence": "insufficient",
                }
        return None
    codes = sorted({p["exam"]["code"] for _, p in rows})
    route = "catalog"
    if hasattr(store, "exam_rows"):
        try:
            remote = store.exam_rows(codes)
            expected = {
                (d["id"], d["sha256"], j): p["exam"]
                for d in docs
                for j, p in enumerate(d["passages"])
                if p.get("exam", {}).get("code") in codes
            }
            found = {(k, h, j): e for k, h, j, e in remote}
            if expected != found:
                return {
                    "answer": "The timetable changed during lookup. Please ask again.",
                    "mode": "paper clarification",
                    "confidence": "insufficient",
                }
            rows = [
                (
                    d,
                    {
                        **p,
                        "exam": found[(d["id"], d["sha256"], d["passages"].index(p))],
                    },
                )
                for d, p in rows
            ]
            route = "sql"
        except (KeyError, ValueError, TypeError, httpx.HTTPError):
            return {
                "answer": "I couldn’t check the current exam records. Please retry.",
                "mode": "paper clarification",
                "confidence": "insufficient",
            }
    # An unprocessed change naming this code cannot safely be ignored.
    for d, p in rows:
        for newer in docs:
            if (
                newer.get("link_only")
                and newer.get("uploaded", "") >= d.get("uploaded", "")
                and re.search(
                    r"\b(revised|rescheduled|postponed|cancelled|corrigendum)\b",
                    newer["original"],
                    re.IGNORECASE,
                )
                and contains(clean(newer["original"]), clean(p["exam"]["code"]))
            ):
                return {
                    "mode": "paper clarification",
                    "confidence": "conflict",
                    "answer": "A possible change to this paper is awaiting verification. Check the newer notice before relying on a date.",
                    "sources": [newer],
                    "status": "related",
                }
    active = resolve(rows)
    if active is None:
        return {
            "mode": "paper clarification",
            "confidence": "conflict",
            "status": "related",
            "sources": list({d["id"]: d for d, _ in rows}.values()),
            "answer": "The notices disagree about this paper. I can’t confirm one date. Check the official datesheets.",
        }
    sources = {}
    claims = []
    lines = []
    for d, p in active:
        e = p["exam"]
        sources[d["id"]] = d
        line = (
            " ".join(filter(None, [d.get("department"), d.get("course"), e["branch"]]))
            + f" · Sem {e['semester']}"
        )
        if e["batch"]:
            line += " · Batch " + e["batch"]
        line += (
            f" — {e['subject']} ({e['code']}) · {printable(e['date'])}, {e['time']} IST"
        )
        if e.get("previous_date"):
            line += f" (rescheduled from {printable(e['previous_date'])})"
        lines.append(line)
        claims.append(
            {
                "text": line,
                "exam": e,
                "source_id": d["id"],
                "page": p["page"],
                "url": d["url"] + "#page=" + str(p["page"]),
            }
        )
    lines.sort(key=lambda line: "rescheduled from" not in line)
    auto = any(d.get("automatic") for d in sources.values())
    if auto:
        lines.insert(
            0, "Automatically extracted. Confirm the time and date in the linked PDF."
        )
    return {
        "mode": "exam rows",
        "retrieval": route,
        "usage": {
            "engine": "structured",
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_usd": 0.0,
        },
        "status": "related",
        "sources": list(sources.values()),
        "claims": claims,
        "confidence": "check source" if auto else "reviewed",
        "answer": "\n".join(lines),
    }
