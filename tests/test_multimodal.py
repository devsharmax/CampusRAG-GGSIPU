import unittest
import shutil
import httpx
from campus.automatic import automatic_document
from campus.batches import batch_value
from campus.papers import lookup, resolve
from campus.engine import scope
from campus.grid import grid_rows
from campus.store import retry_sheet
from campus.visual import vision_candidate
from eval.tables import EXPECTED, fixture, measure

META = {
    "id": "scan",
    "original": "Final Date Sheet USAR B.Tech",
    "url": "https://www.ipu.ac.in/scan.pdf",
    "uploaded": "2026-11-20",
    "sha256": "test",
    "category": "Exams",
}
PAGE = {"page": 11, "text": "USAR B.Tech", "ocr": True, "cells": [EXPECTED]}


class Multimodal(unittest.TestCase):
    @unittest.skipUnless(shutil.which("tesseract"), "requires Tesseract")
    def test_raster(self):
        self.assertTrue(measure(fixture())["target_exact"])

    def test_independent_sessions(self):
        words = [(100, 250, 96, "31.12.2026"), (100, 270, 97, "(Thursday)")]
        for i in range(4):
            words.extend(
                [
                    (260 + 200 * i, 120, 70, str(1 + 2 * i) + '"'),
                    (300 + 200 * i, 120, 97, "Semester"),
                ]
            )
        for i, s in enumerate("02:00 PM TO 05:00 PM".split()):
            words.append((680 + 45 * i, 85, 95, s))
        for i, s in enumerate("ARD403: Social Media Analytics (AIDS)".split()):
            words.append((800 + 38 * i, 210, 95, s))
        words.extend([(820, 235, 95, "(Batch"), (875, 235, 95, "2022-2023)")])
        self.assertEqual(grid_rows(words, 1000, [150, 310]), [EXPECTED])
        wrong = [
            (x, y, c, "(Friday)" if s == "(Thursday)" else s) for x, y, c, s in words
        ]
        self.assertEqual(grid_rows(wrong, 1000, [150, 310]), [])
        shifted = [(x - 400 if y == 85 else x, y, c, s) for x, y, c, s in words]
        self.assertEqual(grid_rows(shifted, 1000, [150, 310]), [])

    def test_search(self):
        doc = automatic_document(META, [PAGE])
        for question in (
            "when is social media analytics exam usar",
            "SMA exam USAR",
            "social media analytcis exam kab hai",
            "USAR Social Media analysys exam",
            "ARD-403 AI&DS batch 2023",
        ):
            with self.subTest(question=question):
                res = lookup(question, [doc], {}, None, scope)
                self.assertEqual(res["claims"][0]["exam"], EXPECTED)
                self.assertTrue(res["claims"][0]["url"].endswith("#page=11"))
        for question in (
            "SMA USAR AIML",
            "SMA USAR batch 2021",
            "SMA sem 3",
            "when is unknown media class exam usar",
            "SMA lab",
            "SMA reappear",
        ):
            self.assertFalse(lookup(question, [doc], {}, None, scope).get("claims"))

    def test_digital(self):
        table = [
            [
                "Exam Date",
                "Timing",
                "Paper Code",
                "Paper Name",
                "Sem",
                "Branch",
                "Batch",
            ],
            [
                "31.12.2026",
                "14:00-17:00",
                "ARD403",
                "Social Media Analytics",
                "7",
                "AIDS",
                "2022-2023",
            ],
        ]
        doc = automatic_document(
            META, [{"page": 1, "text": "datesheet", "tables": [table]}]
        )
        self.assertEqual(
            doc["passages"][0]["exam"], {**EXPECTED, "time": "14:00-17:00"}
        )
        self.assertEqual(batch_value("Batch 2022-23"), "2022–2023")
        self.assertEqual(batch_value("2021,2023 & 2024"), "2021, 2023, 2024")
        self.assertIsNone(batch_value("2023-2021"))
        self.assertIsNone(batch_value("2020-2099"))

    def test_linearize(self):
        page = {
            "page": 1,
            "text": "list",
            "tables": [[["Programme", "Fee"], ["Bachelor of Technology", "INR 2000"]]],
        }
        doc = automatic_document({**META, "original": "Fee circular"}, [page])
        self.assertIn("Fee: INR 2000", doc["passages"][0]["summary"])
        self.assertIsNone(automatic_document(META, [page]))
        page["tables"][0][0][0] = "Student Name"
        self.assertIsNone(
            automatic_document({**META, "original": "Fee circular"}, [page])
        )

    def test_retry_and_conflict(self):
        row = {"doc": META, "status": "pending"}
        self.assertTrue(retry_sheet(row))
        for state in [
            {"status": "approved"},
            {"reviewed": True},
            {"parser_version": "grid2"},
            {"related": {"other": "same PDF"}},
        ]:
            self.assertFalse(retry_sheet({**row, **state}))
        doc = automatic_document(META, [PAGE])
        self.assertIsNone(
            resolve(
                [
                    (doc, {"exam": EXPECTED}),
                    (
                        doc,
                        {"exam": {**EXPECTED, "batch": "2023", "date": "2027-01-02"}},
                    ),
                ]
            )
        )

    def test_local_vision(self):
        def handler(req):
            self.assertEqual(req.url.host, "127.0.0.1")
            return httpx.Response(
                200,
                json={
                    "message": {
                        "content": '{"rows":[{"code":"ARD403","approved":true}]}'
                    }
                },
            )

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            candidate = vision_candidate(b"test", client)[0]
        self.assertNotIn("approved", candidate)
        self.assertIsNone(candidate["date"])
