"""Identify requests for exam timetables and keep link-only evidence separate."""

import re

from retrieval import CONFIG, tokenize


def sheet_terms(question):
    text = question.lower()
    for phrase, replacement in CONFIG["translations"].items():
        text = text.replace(phrase, " " + replacement + " ")
    words = set(tokenize(text))
    if "datesheet" not in words and not {"exam", "schedule"} <= words:
        return None
    return words - set(CONFIG["sheetIgnore"].split())


def matches(title, terms):
    return (
        bool(re.search(CONFIG["sheetTitle"], title, re.I))
        and not re.search(CONFIG["sheetExclude"], title, re.I)
        and terms.issubset(tokenize(title))
    )


def exam_matches(question, doc, filters):
    """Only use fields from the same paper and session."""
    sem = re.search(
        r"\b(?:sem(?:ester)?\s*([1-9]|10)|(10|[1-9])(?:st|nd|rd|th)?\s*sem(?:ester)?)\b",
        question,
        re.I,
    )
    semester = int(sem[1] or sem[2]) if sem else None
    terms = sheet_terms(question)
    if terms is None:
        terms = set(tokenize(question)) - set(
            "exam paper date time timing scheduled held subject code day schedule".split()
        )
        if not terms:
            return []
    terms -= {"sem", "semester", "batch", "theory", "regular"}
    if semester:
        terms = {
            x for x in terms if not re.fullmatch(str(semester) + r"(?:st|nd|rd|th)?", x)
        }
    rows = []
    for p in doc["passages"]:
        e = p.get("exam")
        if not e or any(
            s and e["semester"] != int(s) for s in (semester, filters.get("semester"))
        ):
            continue
        tokens = set(
            tokenize(
                " ".join(
                    [
                        doc.get("course") or "",
                        doc.get("department") or "",
                        e["branch"],
                        e["batch"],
                        e["code"],
                        e["subject"],
                        e["date"],
                    ]
                )
            )
        )
        if terms.issubset(tokens) and (
            sheet_terms(question) is not None
            or e["code"].lower() in terms
            or set(tokenize(e["subject"])).issubset(terms)
        ):
            rows.append(p)
    return sorted(rows, key=lambda p: p["exam"]["date"])
