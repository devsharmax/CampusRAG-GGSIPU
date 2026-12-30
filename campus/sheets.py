"""Identify requests for exam timetables and keep link-only evidence separate."""

import re

from retrieval import CONFIG, tokenize


def sheet_tokens(text):
    for alias, pattern in CONFIG["sheetAliases"].items():
        text = re.sub(r"\b(?:" + pattern + r")\b", alias, text, flags=re.I)
    return set(tokenize(text))


def sheet_tags(doc):
    tags = sheet_tokens(
        " ".join(
            filter(None, [doc["original"], doc.get("department"), doc.get("course")])
        )
    )
    for school, groups in CONFIG["sheetSchools"].items():
        if not doc.get("department") and any(
            tags.issuperset(group) for group in groups
        ):
            tags.add(school)
    for programme, field in CONFIG["sheetProgrammes"].items():
        if programme in tags:
            tags.add(field)
    return tags


def sheet_terms(question):
    text = question.lower()
    for phrase, replacement in CONFIG["translations"].items():
        text = text.replace(phrase, " " + replacement + " ")
    words = sheet_tokens(text)
    if "datesheet" not in words and not {"exam", "schedule"} <= words:
        return None
    return words - set(CONFIG["sheetIgnore"].split())


def matches(doc, terms):
    title = doc["original"]
    return (
        bool(re.search(CONFIG["sheetTitle"], title, re.I))
        and not re.search(CONFIG["sheetExclude"], title, re.I)
        and terms.issubset(sheet_tags(doc))
    )


def sheet_order(doc, required):
    """Keep the principal timetable and its changes together before specialist lists."""
    tags = sheet_tags(doc)
    principal = {"usar": "btech", "usap": "barch"}
    secondary = any(s in required and p not in tags for s, p in principal.items())
    return (
        "phd" in tags,
        secondary,
        "revised" in tags,
        "practical" in tags and "theory" not in tags,
    )
