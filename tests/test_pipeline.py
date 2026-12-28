import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import httpx
import pymupdf
from fastapi.testclient import TestClient

from api import allowed, app
from campus.engine import Index, Service, period, rrf
from campus.generate import compose
from campus.ingest import BASE, Client, extract, parse
from campus.models import ENC, paths
from campus.store import SEEDS, Review, Store
from campus.vectors import windows


class Pipeline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.store = Store("sqlite:///" + str(self.tmp / "test.db"))
        self.addCleanup(self.store.db.dispose)

    def test_parsing(self):
        def row(href, day="03-03-2026", label="Revised calendar"):
            return f'<tr><td><a href="{href}">{label}</a></td><td>{day}</td></tr>'

        html = (
            row("/a.pdf")
            + row("https://evil.example/a.pdf")
            + row("b.pdf", "missing")
            + row("file.pdf", label="Enrolment number")
            + row("//127.0.0.1/x.pdf")
        )
        items = list(parse(html, BASE + "notices.php", "Campus"))
        self.assertEqual([x["url"] for x in items], [BASE + "a.pdf"])
        self.assertEqual(items[0]["uploaded"], "2026-03-03")

    def test_robots(self):
        def handle(req):
            return httpx.Response(200, text="User-agent: *\nDisallow: /private")

        with httpx.Client(transport=httpx.MockTransport(handle)) as h:
            c = Client(h)
            with self.assertRaises(PermissionError):
                c.fetch(BASE + "private/a.pdf")
            with self.assertRaises(PermissionError):
                c.fetch("https://example.org/")

    def test_pdf(self):
        file = self.tmp / "fixture.pdf"
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text(
            (40, 80),
            "Synthetic engineering notice. Test the date 01.02.2030 and enough text to avoid OCR in this fixture.",
        )
        doc.save(file)
        doc.close()
        result = extract(file)
        self.assertEqual(result[0]["dates"], ["01.02.2030"])
        self.assertFalse(result[0]["ocr"])

    def test_revision(self):
        d = next(x for x in SEEDS if x["id"] == "usar")
        meta = {
            k: d[k]
            for k in ("id", "original", "url", "uploaded", "listings", "category")
        }
        self.assertEqual(self.store.stage(meta, d["sha256"], [], {}), "unchanged")
        digest = "0" * 64
        self.assertEqual(self.store.stage(meta, digest, [{"page": 1}], {}), "pending")
        self.assertNotIn(d, self.store.public())
        r = Review(
            id="usar",
            sha256=d["sha256"],
            label="Synthetic title",
            issued=d["issued"],
            keywords="synthetic",
            category="Exams",
            passages=[dict(page=1, summary="Synthetic example only.")],
            supersedes=["barch"],
        )
        with self.assertRaises(ValueError):
            self.store.publish(r)
        self.store.publish(r.model_copy(update={"sha256": digest}))
        self.assertNotIn("barch", [x["id"] for x in self.store.public()])
        self.store.block("usar", "conflict")
        self.assertNotIn("usar", [x["id"] for x in self.store.public()])

    def test_withdraw(self):
        service = Service(self.store)
        self.assertTrue(service.ask("USAR BTech", {})["sources"])
        self.store.block("usar", "withdrawn")
        self.assertFalse(service.ask("USAR BTech", {})["sources"])

    def test_temporal(self):
        self.assertEqual(
            period("next week", date(2026, 12, 27)),
            (date(2026, 12, 28), date(2027, 1, 3)),
        )
        idx = Index(SEEDS, "lexical")
        self.assertEqual(
            idx.search("tomorrow", {}, day=date(2026, 12, 28))[0][0]["id"], "usbas"
        )
        self.assertFalse(idx.search("tomorrow", {}, day=date(2028, 1, 1)))
        self.assertEqual(idx.search("होली कब है?", {})[0][0]["id"], "holidays")
        self.assertFalse(idx.search("B.Arch semester 2", {}))
        self.assertTrue(idx.search("B.Arch semester 3", {}))
        self.assertEqual(
            idx.search("What documents are needed?", {}, "usbas")[0][0]["id"], "usbas"
        )

    def test_unsafe_output(self):
        with (
            patch.dict(os.environ, LLM_BASE_URL="http://127.0.0.1:8921/v1"),
            patch("campus.generate.httpx.post") as request,
        ):
            request.return_value.json.return_value = {
                "choices": [{"message": {"content": '{"evidence":[99]}'}}]
            }
            self.assertEqual(compose("question", ["safe"])[0], [0])

    def test_rank(self):
        self.assertEqual(rrf([1, 2, 3], [2, 4, 1])[0], 2)
        self.assertEqual(list(windows("a b c d", 3, 1)), ["a b c", "c d"])
        with self.assertRaises(ValueError):
            list(windows("hello", 3, 3))

    def test_validation(self):
        self.assertTrue(allowed("test", 0, 1))
        self.assertFalse(allowed("test", 1, 1))
        self.assertTrue(allowed("test", 61, 1))
        with TestClient(app) as c:
            self.assertEqual(
                c.post("/v1/ask", json={"question": "x" * 8500}).status_code, 413
            )
            response = c.post(
                "/v1/ask/stream", json={"question": "When are the USAR B.Tech exams?"}
            )
            rows = [json.loads(s) for s in response.text.splitlines()]
            self.assertEqual(rows[-1]["event"], "done")
            self.assertEqual(rows[1]["event"], "claim")
            self.assertEqual(rows[1]["claim"]["source_id"], "usar")
            self.assertEqual(c.get("/v1/notices?semester=5").json()[0]["id"], "barch")
            self.assertEqual(c.get("/v1/notices/missing").status_code, 404)

    @unittest.skipUnless(paths(ENC)[0].exists(), "Download models first")
    def test_neural(self):
        idx = Index(SEEDS)
        for mode in ["dense", "hybrid", "reranked"]:
            self.assertEqual(
                idx.search("MPO counselling", {}, mode=mode)[0][0]["id"], "mpo"
            )

    def test_temporal_paper_alignment(self):
        idx = Index(SEEDS, "lexical")
        self.assertFalse(idx.search("ARD205 tomorrow", {}, day=date(2027, 1, 5)))
        self.assertEqual(
            idx.search("ARD305 tomorrow", {}, day=date(2027, 1, 5))[0][1], 1
        )
        self.assertFalse(idx.search("unrelated question 2027", {}))
        self.assertFalse(idx.search("what about my pizza?", {}, prior="usar"))

    def test_duplicate_title(self):
        d = next(x for x in SEEDS if x["id"] == "barch")
        meta = {
            **{k: d[k] for k in ("original", "uploaded", "listings", "category")},
            "url": BASE + "changed.pdf",
            "id": "changed",
        }
        self.store.stage(meta, "4" * 64, [{}], {})
        self.assertFalse(any(x["id"] == "barch" for x in self.store.public()))
        self.assertEqual(
            next(x for x in self.store.rows() if x["doc"]["id"] == "barch")["status"],
            "conflict",
        )

    def test_incremental_fetch(self):
        from campus.ingest import sync
        from unittest.mock import Mock

        html = '<table><tr><td><a href="/fixture.pdf">Test row</a></td><td>12-12-2026</td></tr></table>'
        listing = httpx.Response(200, text=html)
        pdf = httpx.Response(200, content=b"%PDF-test", headers={"etag": "one"})
        with patch("campus.store.SEEDS", []):
            store = Store("sqlite:///" + str(self.tmp / "blank.db"))
        self.addCleanup(store.db.dispose)
        client = Mock()
        client.fetch.side_effect = (
            [listing] * 4 + [pdf] + [listing] * 4 + [httpx.Response(304)]
        )
        with (
            patch("campus.ingest.HOME", self.tmp),
            patch("campus.ingest.extract", return_value=[{"page": 1}]) as extract,
        ):
            self.assertEqual(sync(store, client, limit=1)["pending"], 1)
            self.assertEqual(sync(store, client, limit=1)["unchanged"], 1)
            self.assertEqual(extract.call_count, 1)
            self.assertEqual(
                client.fetch.call_args.kwargs["headers"], {"If-None-Match": "one"}
            )
