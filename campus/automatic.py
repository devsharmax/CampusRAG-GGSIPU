"""Construct searchable, page-bound excerpts for ordinary public notices."""

import re
from collections import Counter
from datetime import datetime

from retrieval import tokenize
from .batches import BRANCH, batch_value

# Keep disambiguation, private lists and administrative decisions in the queue.
REVIEW_TITLE = re.compile(
    r"\b(proposed|provisional|supersed\w*|withdraw\w*|cancell?\w*|corrigendum|"
    r"revised|revis(?:ion|ing)|postpon\w*|reschedul\w*|merit list|personal|"
    r"confidential|results?|verification of documents|constitute a committee|payroll|refund order)\b",
    re.IGNORECASE,
)
SENSITIVE = re.compile(
    r"\b(?:roll|enrol+l?ment|application|registration|aadhaar|aadhar|account|mobile|phone)\s*(?:numbers?|nos?\b|ids?\b|#)"
    r"|\b(?:candidate|student|father|mother)[’']?s?\s+name\b|\bname of (?:the )?(?:candidate|student)"
    r"|\b(?:ipu\d{7,}|\d{10,}|\d{4}[ -]\d{4}[ -]\d{4})\b|\bdate of birth\b"
    r"|\b(?:ignore (?:all|previous)|system prompt|disregard previous|developer message)\b",
    re.IGNORECASE,
)
CONTACT = re.compile(
    r"@|https?://|www\.|(?:\+91|\b0\d{2,4})[ -]?\d{7,10}\b", re.IGNORECASE
)
BOILERPLATE = re.compile(
    r"^(?:guru gobind singh|sector[ -]?16|new delhi|copy to\b|f[.]?\s*no[.:]|page \d|signed by|sd/-|\([A-Za-z. ]+\)$)",
    re.IGNORECASE,
)


def passages_for(page):
    # Do not flatten rows in a timetable or silently publish a guessed scan.
    if any(len(table) > 1 for table in page.get("tables", [])) or (
        page.get("ocr") and page.get("confidence", 0) < 90
    ):
        return []
    lines = []
    for line in page["text"].splitlines():
        line = " ".join(line.split())
        if not line or BOILERPLATE.search(line):
            continue
        if CONTACT.search(line):
            # Strip the contact or external URL instead of creating a clickable link.
            line = CONTACT.split(line, 1)[0].strip()
            if len(line) < 30:
                continue
        lines.append(line)
    body = " ".join(lines)
    if len(body) < 65 or len(re.findall(r"[a-zA-Z]{3,}", body)) < 9:
        return []
    if sum(ch.isdigit() for ch in body) > 0.18 * len(body):
        return []
    chunks = []
    current = ""
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", body):
        for word in sentence.split():
            if len(word) > 200:
                return []
            if len(current) + len(word) > 850:
                chunks.append(current)
                current = ""
            current = (current + " " + word).strip()
        if len(current) > 410:
            chunks.append(current)
            current = ""
    if current:
        chunks.append(current)
    return [{"page": page["page"], "summary": s} for s in chunks if len(s) >= 25]


def digital_rows(table):
    if not table or not table[0]:
        return
    aliases = {
        "paper name": "subject",
        "exam date": "date",
        "paper id": "paper code",
        "sem": "semester",
        "programme branch": "branch",
        "timing": "time",
    }
    fields = [" ".join((v or "").lower().split()) for v in table[0]]
    fields = [aliases.get(f, f) for f in fields]
    keys = ["date", "time", "paper code", "subject", "semester", "branch", "batch"]
    if not all(fields.count(k) == 1 for k in keys):
        return
    for row in table[1:]:
        if len(row) != len(fields):
            continue
        day, time, code, subject, sem, branch, batch = [
            " ".join((row[fields.index(k)] or "").split()) for k in keys
        ]
        branch = branch.upper().replace(" ", "")
        try:
            date = datetime.strptime(
                day.replace("/", "-").replace(".", "-"), "%d-%m-%Y"
            ).date()
        except ValueError:
            continue
        if not (
            re.fullmatch(r"[A-Z]{2,6}\d{3}[A-Z]?", code)
            and re.fullmatch(r"[A-Za-z0-9 +&.,-]{3,100}", subject)
            and re.fullmatch(r"[1-9]|10", sem)
            and re.fullmatch(r"[A-Z][A-Z&-]{1,11}", branch)
            and batch_value(batch)
            and re.fullmatch(
                r"(?:[01]\d|2[0-3]):[0-5]\d\s*[-–]\s*(?:[01]\d|2[0-3]):[0-5]\d", time
            )
            and time[:5] < time[-5:]
        ):
            continue
        yield {
            "date": date.isoformat(),
            "time": time,
            "semester": int(sem),
            "branch": BRANCH.get(branch, branch),
            "batch": batch_value(batch),
            "code": code,
            "subject": subject,
        }


def table_rows(page):
    """Only linearize complete, bounded digital rows with distinct headers."""
    if page.get("ocr"):
        return []
    result = []
    for table in page.get("tables", []):
        if not table or len(table) < 2 or not 2 <= len(table[0]) <= 12:
            continue
        headers = [" ".join((v or "").split()) for v in table[0]]
        if not all(headers) or len(set(h.lower() for h in headers)) != len(headers):
            continue
        if any(SENSITIVE.search(" ".join(v or "" for v in row)) for row in table):
            return []
        for row in table[1:]:
            if len(row) != len(headers) or not all(v and v.strip() for v in row):
                continue
            summary = " · ".join(
                f"{k}: {' '.join(v.split())}" for k, v in zip(headers, row)
            )
            if (
                25 <= len(summary) <= 850
                and not CONTACT.search(summary)
                and not SENSITIVE.search(summary)
            ):
                result.append(
                    {
                        "page": page["page"],
                        "summary": summary,
                        "fields": dict(
                            zip(
                                headers, [" ".join(v.split()) for v in row], strict=True
                            )
                        ),
                    }
                )
    return result


def schedule_passages(pages):
    results = {}
    for p in pages:
        cells = list(p.get("cells", []))
        if not p.get("ocr"):
            for table in p.get("tables", []):
                cells.extend(digital_rows(table))
        for e in cells:
            key = tuple(e[k] for k in ("branch", "semester", "batch", "code"))
            if key in results:
                if results[key]["exam"] != e:
                    return []
                continue
            summary = "{branch} · Semester {semester} · Batch {batch} · {date}, {time} · {code} {subject}".format(
                **e
            )
            if not SENSITIVE.search(summary) and not CONTACT.search(summary):
                results[key] = {"page": p["page"], "summary": summary, "exam": e}
    return list(results.values())


def automatic_document(meta, pages):
    if (
        not pages
        or REVIEW_TITLE.search(meta["original"])
        or SENSITIVE.search(meta["original"])
    ):
        return None
    if any(
        SENSITIVE.search(p["text"])
        or any(SENSITIVE.search(f["text"]) for f in p.get("figures", []))
        for p in pages
    ):
        return None
    # A schedule needs row-level validation. A high average OCR score alone
    # cannot verify a paper code, time or revised date.
    title = meta["original"]
    schedule = bool(
        re.search(
            r"date[ -]*sheet|time[ -]*table|exam(?:ination)? schedule", title, re.I
        )
    )
    if schedule:
        meta = dict(meta)
        if re.search(r"\bb[ .-]*tech\b", title, re.I):
            meta.setdefault("course", "B.Tech")
        if re.search(
            r"\bUSAR\b|University School of Automation (?:and|&) Robotics", title, re.I
        ) or all(x in title.upper() for x in ("A&R", "AI&DS", "IIOT", "AIML")):
            meta.setdefault("department", "USAR")
        passages = schedule_passages(pages)
        if meta.get("department") == "USAR":
            passages = [
                p
                for p in passages
                if p["exam"]["branch"] in {"AI&DS", "AI&ML", "AR", "IIOT", "RA"}
            ]
        if passages:
            meta = {
                **meta,
                "semesters": sorted({p["exam"]["semester"] for p in passages}),
            }
    else:
        passages = []
        for page in pages:
            for row in table_rows(page):
                passages.append({**row, "kind": "table"})
            for chunk in passages_for(page):
                passages.append(
                    {**chunk, "kind": "scan" if page.get("ocr") else "text"}
                )
            for figure in page.get("figures", []):
                # A figure can supply prose labels, never guessed numerical chart values.
                if re.search(r"\d", figure["text"]):
                    continue
                for chunk in passages_for(
                    {**figure, "ocr": True, "page": page["page"]}
                ):
                    passages.append({**chunk, "kind": "figure"})
    if not passages or len(passages) > (300 if schedule else 40):
        return None
    for p in passages:
        if schedule:
            context = " · ".join(
                filter(
                    None, [meta.get("department"), meta.get("course"), meta.get("year")]
                )
            )
            if context:
                p["summary"] = context + " · " + p["summary"]
    words = Counter(tokenize(" ".join(p["summary"] for p in passages)))
    keywords = list(
        dict.fromkeys([*tokenize(meta["original"]), *list(dict(words.most_common(60)))])
    )
    if not keywords:
        return None
    return {
        **meta,
        "label": meta["original"][:200],
        "issued": None,
        "keywords": " ".join(keywords),
        "passages": passages,
        "automatic": True,
        "ocr": any(p.get("kind") == "figure" for p in passages)
        or any(
            p.get("ocr") and any(s["page"] == p["page"] for s in passages)
            for p in pages
        ),
        "indexed_pages": len({s["page"] for s in passages}),
        "page_count": len(pages),
    }
