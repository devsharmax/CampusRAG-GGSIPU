import unittest
from unittest.mock import patch

from campus.engine import Service


def notice(name, day, previous=None, branch="AI&DS", batch="2021–2023", auto=False):
    exam = {
        "date": day,
        "time": "2 pm–5 pm",
        "code": "ARD425",
        "subject": "E-Commerce",
        "branch": branch,
        "semester": 7,
        "batch": batch,
    }
    if previous:
        exam["previous_date"] = previous
    return {
        "id": name,
        "sha256": name,
        "label": name,
        "original": "B.Tech timetable",
        "category": "Exams",
        "uploaded": "2026-12-09" if previous else "2026-11-20",
        "course": "B.Tech",
        "department": "USAR",
        "semesters": [7],
        "year": "2026-27",
        "keywords": "exam",
        "url": "https://www.ipu.ac.in/" + name + ".pdf",
        "passages": [{"summary": "E-Commerce " + day, "page": 1, "exam": exam}],
        "automatic": auto,
    }


class Store:
    def __init__(self, docs):
        self.docs = docs

    def public(self):
        return self.docs

    def exam_rows(self, codes):
        return [
            (d["id"], d["sha256"], 0, d["passages"][0]["exam"])
            for d in self.docs
            if d["passages"] and d["passages"][0]["exam"]["code"] in codes
        ]


class Timetable(unittest.TestCase):
    def setUp(self):
        self.old = notice("original", "2026-12-18")
        self.new = notice("revision", "2027-01-05", "2026-12-18")
        self.db = Store([self.old, self.new])
        self.svc = Service(self.db)
        self.svc.mode = "lexical"

    @patch("campus.engine.generate", side_effect=AssertionError("No model needed"))
    def test_aliases_and_replacement(self, _):
        for term in [
            "E commerce",
            "eCommerce",
            "E-Commerce",
            "electronic commerce",
            "ARD-425",
            "ard425",
        ]:
            r = self.svc.ask(f"When is my {term} exam?", {})
            self.assertEqual(r["retrieval"], "sql")
            self.assertEqual(len(r["claims"]), 1)
            self.assertIn("5 January 2027", r["answer"])
            self.assertIn("rescheduled from 18 December 2026", r["answer"])
            self.assertTrue(r["claims"][0]["url"].endswith("revision.pdf#page=1"))

    def test_partial_revision(self):
        self.db.docs.append(
            notice("other", "2026-12-18", branch="AI&ML", batch="2021 and 2023")
        )
        self.assertEqual(len(self.svc.ask("ARD425", {})["claims"]), 2)
        self.assertIn("18 December 2026", self.svc.ask("ARD425 AIML", {})["answer"])
        self.assertFalse(self.svc.ask("ARD425 AIML batch 2022", {})["sources"])
        self.assertFalse(self.svc.ask("ARD425", {"semester": 5})["sources"])

    def test_ambiguous_revision(self):
        self.new["passages"][0]["exam"].pop("previous_date")
        result = self.svc.ask("Ecommerce exam", {})
        self.assertEqual(result["confidence"], "conflict")
        self.assertFalse(result["claims"])
        self.assertNotIn("January", result["answer"])

    def test_recheck_sql(self):
        self.db.exam_rows = lambda codes: []
        self.assertFalse(self.svc.ask("ARD425", {})["claims"])

    def test_automatic_warning(self):
        self.old["automatic"] = True
        self.db.docs = [self.old]
        self.assertEqual(self.svc.ask("ARD425", {})["confidence"], "check source")

    def test_pending_change(self):
        self.db.docs.append(
            {
                **self.new,
                "id": "pending",
                "original": "Revised ARD425",
                "passages": [],
                "link_only": True,
            }
        )
        self.assertEqual(self.svc.ask("ARD425", {})["confidence"], "conflict")
