"""Verify the grader catches failures even when the correct PDF is retrieved."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from campus.engine import Service
from eval.exams import CASES, Snapshot, check, evaluate
from eval.report import save


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.case = next(c for c in CASES if c["q"] == "When is the E-Commerce exam?")
        service = Service(Snapshot(None))
        service.mode = "lexical"
        self.result = service.ask(self.case["q"], {})
        self.assertEqual(check(self.case, self.result), [])

    def test_unsupported_answer_despite_correct_citation(self):
        self.result["answer"] = self.result["answer"].replace(
            "5 January 2027", "18 December 2026"
        )
        self.assertIn("answer text", check(self.case, self.result))

    def test_wrong_page(self):
        self.result["claims"][0]["url"] += "#page=17"
        self.assertIn("citations", check(self.case, self.result))

    def test_wrong_programme(self):
        self.result["claims"][0]["exam"]["branch"] = "IT"
        self.assertIn("paper rows", check(self.case, self.result))

    def test_bad_refusal(self):
        self.assertTrue(
            check(
                {"want": []},
                {"claims": [], "answer": "I couldn’t verify it, try 5 January 2027."},
            )
        )

    @patch("httpx.post", side_effect=AssertionError("External call in offline run"))
    def test_suite_and_gate(self, _):
        rows = evaluate()
        self.assertEqual(len(rows), 30)
        self.assertEqual([r["q"] for r in rows if r["issues"]], [])
        rows[0]["issues"] = ["answer text"]
        report = {
            "checks": rows,
            "live": [],
            "policy": {"temporal_case_hit": 1},
            "ranking": {
                "hybrid": {
                    "top1": 1,
                    "recall@5": 1,
                    "MRR": 1,
                    "NDCG@5": 1,
                    "median_ms": 2,
                }
            },
        }
        with TemporaryDirectory() as tmp, patch("builtins.print"):
            self.assertEqual(save(report, Path(tmp)), 1)
            self.assertIn("answer text", (Path(tmp) / "report.html").read_text())
