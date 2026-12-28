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
