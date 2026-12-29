import unittest
from unittest.mock import patch

from campus.automatic import automatic_document
from campus.engine import Service
from campus.store import SEEDS


class Catalog:
    semantic_enabled = True

    def __init__(self, docs):
        self.docs = docs

    def public(self):
        return self.docs

    def semantic(self, q):
        return {(self.docs[0]["id"], 0): 0.9}


class HostedSearch(unittest.TestCase):
    def service(self, docs):
        svc = Service(Catalog(docs))
        svc.mode = "lexical"
        return svc

    def test_row_alignment(self):
        fields = [
            "Date",
            "Time",
            "Paper Code",
            "Subject",
            "Semester",
            "Branch",
            "Batch",
        ]
        row = [
            "14/12/2026",
            "14:00-17:00",
            "PC303",
            "Compiler Design",
            "5",
            "CSE",
            "2024",
        ]
        second = ["15/12/2026", "10:00-13:00", "PC105", "Physics", "1", "CSE", "2026"]
        meta = {
            **SEEDS[0],
            "original": "Final datesheet B.Tech",
            "course": "B.Tech",
            "department": "USICT",
            "category": "Exams",
        }

        def extract(rows):
            return automatic_document(
                meta,
                [{"page": 10, "text": "Final datesheet", "tables": [[fields, *rows]]}],
            )

        self.assertIsNone(extract([["31/02/2026", *row[1:]]]))
        self.assertIsNone(extract([row, ["16/12/2026", *row[1:]]]))
        svc = self.service([extract([row, second])])
        for q in [
            "B.Tech CSE 5th semester datesheet",
            "When is PC303?",
            "CSE sem 5 datesheet",
        ]:
            result = svc.ask(q, {})
            self.assertEqual([c["exam"]["code"] for c in result["claims"]], ["PC303"])
            self.assertTrue(result["claims"][0]["url"].endswith("#page=10"))
        self.assertFalse(svc.ask("CSE sem 5 datesheet", {"semester": 1})["claims"])

    @patch(
        "campus.engine.generate",
        return_value=(
            "summary",
            {"engine": "generated", "input_tokens": 1, "output_tokens": 1},
        ),
    )
    def test_comparison(self, generate):
        svc = self.service(SEEDS)
        result = svc.ask("Compare USLLS and USBAS PhD interview dates", {})
        self.assertEqual(result["mode"], "comparison")
        self.assertEqual(len({c["source_id"] for c in result["claims"]}), 2)
        self.assertEqual(result["usage"]["output_tokens"], 2)
        self.assertEqual(generate.call_count, 2)

    def test_wrong_year_only_vector_hit(self):
        def doc(key, label):
            return {
                **SEEDS[0],
                "id": key,
                "original": label,
                "label": label,
                "automatic": True,
                "keywords": label.lower(),
                "passages": [{"page": 1, "summary": label}],
            }

        svc = self.service(
            [
                doc("wrong", "Teachers start in 2027"),
                doc("right", "OCES 2027 will start in August 2027"),
            ]
        )
        for enabled in (True, False):
            svc.store.semantic_enabled = enabled
            result = svc.ask("When does OCES 2027 start?", {})
            self.assertEqual(result["sources"][0]["id"], "right")
            self.assertEqual(result["mode"], "hybrid" if enabled else "lexical")
