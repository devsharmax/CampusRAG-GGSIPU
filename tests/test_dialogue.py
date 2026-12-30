import os
import unittest
from unittest.mock import patch, Mock

from campus.automatic import automatic_document
from campus.dialogue import digest, normalize, semantic_hint
from campus.engine import Service
from campus.generate import generate
from campus.store import SEEDS


class Conversation(unittest.TestCase):
    def setUp(self):
        self.store = Mock(semantic_enabled=False)
        self.store.public.return_value = SEEDS
        self.svc = Service(self.store)
        self.svc.mode = "lexical"
        env = patch.dict(os.environ, LLM_BASE_URL="off")
        env.start()
        self.addCleanup(env.stop)

    def test_topic_switch_and_references(self):
        result = self.svc.ask(
            "What documents should I bring?", {}, history=["water", "usbas"]
        )
        self.assertEqual(result["sources"][0]["id"], "usbas")
        self.assertIn("originals", result["response"][0]["text"])
        self.assertIn("research proposal", result["answer"])
        claim = result["claims"][result["response"][0]["refs"][0]]
        self.assertTrue(claim["url"].endswith("#page=" + str(claim["page"])))
        next_reply = self.svc.ask("When is Diwali?", {}, history=["usbas"])
        self.assertEqual(next_reply["sources"][0]["id"], "holidays")
        self.assertIn("29 October", next_reply["response"][0]["text"])
        self.assertFalse(self.svc.ask("And the fee?", {}, history=["usbas"])["sources"])
        self.assertFalse(
            self.svc.ask("Where is it?", {"category": "Exams"}, history=["usbas"])[
                "sources"
            ]
        )

    def test_topics(self):
        for q, doc in [
            ("MPO counceling kab hai?", "mpo"),
            ("Check internal marks", "marks"),
            ("When is the Clarivate webniar?", "webinar"),
            ("D-block water supply", "water"),
            ("What is UGC NET validity?", "net"),
        ]:
            with self.subTest(question=q):
                self.assertEqual(self.svc.ask(q, {})["sources"][0]["id"], doc)
        result = self.svc.ask("summarize admissions updates", {})
        self.assertGreater(len(result["response"]), 1)
        self.assertLessEqual(len(result["response"]), 5)
        self.assertEqual(normalize("IIoT end sem datesheet"), "IIoT end term datesheet")

    def test_figure_and_table(self):
        text = "The library will hold an orientation workshop for students and research scholars at the central library."
        page = {"text": "", "page": 2, "figures": [{"text": text, "confidence": 96}]}
        meta = {"original": "Library orientation"}
        self.assertEqual(
            automatic_document(meta, [page])["passages"][0]["kind"], "figure"
        )
        for t, confidence in [
            (text, 70),
            ("Student name " + text, 98),
            (text + " 880", 99),
        ]:
            self.assertIsNone(
                automatic_document(
                    meta, [{**page, "figures": [{"text": t, "confidence": confidence}]}]
                )
            )

    @patch.dict(os.environ, LLM_BASE_URL="http://llm:8080/v1")
    @patch("httpx.post")
    def test_invalid_citation_or_changed_code(self, post):
        def mock_answer(s):
            post.return_value.json.return_value = {
                "choices": [{"message": {"content": s}, "finish_reason": "stop"}]
            }

        mock_answer("Registration closes on 20 March. [2]")
        evidence = ["Registration closes on 20 March.", "Bring your ID card."]
        self.assertIsNone(generate("Registration deadline?", evidence)[0])
        mock_answer("Registration closes on 20 March. [1]")
        answer, usage = generate("Registration", evidence)
        self.assertEqual(usage["refs"], [0])
        mock_answer("Workshop registration for 2028")
        self.assertFalse(semantic_hint("Workshop registration 2027"))
        mock_answer('{"1":"The fee is 5000.","2":"Bring your ID card."}')
        parts = [{"text": t, "refs": [i]} for i, t in enumerate(evidence)]
        self.assertEqual(digest("summary", parts, parts), parts)
