"""Construct searchable, page-bound excerpts for ordinary public notices."""

import re
from collections import Counter

from retrieval import tokenize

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


def automatic_document(meta, pages):
    if (
        not pages
        or REVIEW_TITLE.search(meta["original"])
        or SENSITIVE.search(meta["original"])
    ):
        return None
    if any(SENSITIVE.search(p["text"]) for p in pages):
        return None
    # A schedule needs row-level validation. A high average OCR score alone
    # cannot verify a paper code, time or revised date.
    if re.search(r"date\s*sheet|time\s*table", meta["original"], re.IGNORECASE) and any(
        p.get("ocr") or p.get("tables") for p in pages
    ):
        return None
    passages = [s for p in pages for s in passages_for(p)]
    if not passages or len(passages) > 40:
        return None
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
        "ocr": any(
            p.get("ocr") and any(s["page"] == p["page"] for s in passages)
            for p in pages
        ),
        "indexed_pages": len({s["page"] for s in passages}),
        "page_count": len(pages),
    }
