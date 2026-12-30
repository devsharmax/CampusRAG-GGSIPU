"""Exercise the complete snapshot and rolling read window without changing live state."""

import json
import tempfile
import unittest
from pathlib import Path

from campus.engine import Service
from campus.store import SEEDS, Store
from retrieval import ROOT


class WindowTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store("sqlite:///" + str(Path(tmp.name) / "window.db"))
        self.addCleanup(self.store.db.dispose)
        self.service = Service(self.store)
        self.service.mode = "lexical"

    def test_every_notice_has_a_cited_answer(self):
        cases = json.loads((ROOT / "eval/cases.json").read_text())
        touched = set()
        for q, target, page, expected in cases:
            with self.subTest(question=q):
                a = self.service.ask(q, {})
                if not target:
                    self.assertFalse(a["claims"])
                    continue
                self.assertEqual(a["sources"][0]["id"], target)
                self.assertTrue(
                    any(
                        c["source_id"] == target
                        and c["page"] == page
                        and expected in c["text"]
                        and c["url"] == a["sources"][0]["url"] + "#page=" + str(page)
                        for c in a["claims"]
                    )
                )
                touched.add(target)
        self.assertEqual(touched, {d["id"] for d in SEEDS})
        self.assertEqual(len(touched), 30)
        self.assertEqual(len({d["sha256"] for d in SEEDS}), 30)

    def test_collections(self):
        for query in (
            "Show all notices",
            "last 30 notices",
            "Summarize the past 30 notices",
        ):
            result = self.service.ask(query, {})
            self.assertEqual(result["sources"], self.store.public())
            self.assertEqual(len({c["source_id"] for c in result["claims"]}), 30)
        interviews = self.service.ask("When are the Ph.D. interviews?", {})["sources"]
        self.assertEqual(
            {d["department"] for d in interviews},
            {"USLLS", "USE", "USMS", "USARD", "USAP", "USBAS"},
        )
        self.assertFalse(
            self.service.ask("List all interviews", {"category": "Exams"})["claims"]
        )
        deadlines = self.service.ask("List all deadlines", {})
        self.assertEqual(
            deadlines["sources"], [d for d in self.store.public() if d.get("deadlines")]
        )
        self.assertFalse(
            self.service.ask("Show all notices for MBA hostel fees", {})["sources"]
        )

    def test_sheet_requests_and_active_filters(self):
        for q in [
            "datesheet",
            "Show exam datesheets",
            "give me date sheet",
            "time table",
            "डेटशीट",
        ]:
            r = self.service.ask(q, {}, prior="marks")
            self.assertIn("bds", [d["id"] for d in r["sources"]])
            self.assertNotIn("marks", [d["id"] for d in r["sources"]])
            self.assertTrue(r["claims"])
        r = self.service.ask("datesheet", {"department": "USARD"})
        self.assertFalse(r["sources"])
        self.assertIn("exam_datesheet.php", r["answer"])
        r = self.service.ask("B.Tech datesheet", {})
        self.assertEqual([d["id"] for d in r["sources"]], ["usar"])
        self.assertEqual(
            len(self.service.ask("all notices of past 2 months", {})["sources"]), 30
        )

    def test_school_sheets(self):
        def add(key, title, department=None):
            doc = {
                **SEEDS[0],
                "id": key,
                "original": title,
                "category": "Exams",
                "department": department,
                "course": None,
                "passages": [],
                "link_only": True,
            }
            with self.store.db.begin() as c:
                self.store.write(c, key, {"status": "approved", "doc": doc})

        add("robotics", "Final Date Sheet B.Tech (A&R, AI&DS, IIOT & AIML)")
        add("architecture", "Final Datesheet of B.ARCH")
        add("planning", "Final date sheet Master of Planning")
        add("research", "Final date sheet for Ph.D. (USAP, USBT)")
        add("old", "Proposed Date Sheet for B.Arch")
        add("metadata", "Final date sheet for programmes", "USAR")

        def ids(q, **filters):
            return [d["id"] for d in self.service.ask(q, filters)["sources"]]

        self.assertEqual(ids("USAR datesheet")[0], "robotics")
        self.assertIn("metadata", ids("give me the USAR time table"))
        self.assertEqual(ids("USAP datesheet")[0], "architecture")
        self.assertEqual(
            ids("datesheet", department="USAP", course="B.Arch")[0], "architecture"
        )
        self.assertIn(
            "planning", ids("University School of Architecture and Planning datesheet")
        )
        self.assertNotIn("old", ids("USAP datesheet"))
        self.assertFalse(ids("USAR datesheet", department="USARD"))
        self.assertFalse(ids("USAP datesheet", category="Admissions"))

    def test_calendar_expiry(self):
        from datetime import date
        from campus.store import active_upload

        self.assertTrue(active_upload("2026-10-29", date(2026, 12, 28)))
        self.assertFalse(active_upload("2026-10-28", date(2026, 12, 28)))
        self.assertFalse(active_upload("2026-12-31", date(2027, 2, 28)))
        self.assertTrue(active_upload("2023-12-31", date(2024, 2, 28)))
        self.assertFalse(active_upload("2023-12-31", date(2024, 2, 29)))
        self.assertFalse(active_upload("2027-01-01", date(2026, 12, 28)))

    def test_no_fixed_record_cap(self):
        before = self.service.ask("Show all notices", {})["sources"]
        old = before[-1]
        future = {
            **old,
            "id": "fixture",
            "uploaded": "2030-01-01",
            "url": "https://www.ipu.ac.in/fixture.pdf",
            "sha256": "a" * 64,
        }
        with self.store.db.begin() as c:
            self.store.write(c, "fixture", {"doc": future, "status": "approved"})
        after = self.service.ask("Show all notices", {})["sources"]
        self.assertEqual(after, [future, *before])
        self.assertEqual(len(self.store.rows()), 31)
        self.store.block("fixture", "withdrawn")
        self.assertEqual(self.service.ask("Show all notices", {})["sources"], before)
