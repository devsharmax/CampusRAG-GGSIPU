from datetime import date
import json
import unittest
from fastapi.testclient import TestClient
from api import app
from retrieval import ROOT, NOTICES, CONFIG
from campus.store import SEEDS

client = TestClient(app)


class TestSnapshot(unittest.TestCase):
    def test_cases(self):
        for q, target, *category in json.loads((ROOT/'tests/cases.json').read_text()):
            with self.subTest(q=q):
                r = client.post('/v1/ask', json={'question': q, 'category': next(iter(category), 'All')})
                self.assertEqual(r.status_code, 200)
                body = r.json()
                self.assertEqual(body['status'], 'related' if target else 'unavailable')
                self.assertEqual([s['id'] for s in body['sources']][:1], [target] if target else [])

    def test_input(self):
        for obj in [{'question':'  '}, {'question':'a'*501}, {'question':'net','category':'Other'}]:
            self.assertEqual(client.post('/v1/ask', json=obj).status_code, 422)

    def test_metadata(self):
        self.assertCountEqual(client.get('/v1/notices').json(), SEEDS)
        self.assertEqual(len({d['url'] for d in NOTICES}), len(NOTICES))
        self.assertEqual({d['id'] for d in NOTICES}, set(CONFIG['topics']))
        for d in NOTICES:
            self.assertTrue(d['url'].startswith('https://www.ipu.ac.in/'))
            self.assertRegex(d['sha256'], r'^[a-f0-9]{64}$')
            uploaded = date.fromisoformat(d['uploaded'])
            if d['issued']:
                self.assertLessEqual(date.fromisoformat(d['issued']), uploaded)
            for p in d['passages']:
                self.assertGreater(p['page'], 0)
                self.assertTrue(p['summary'])

    def test_frontend(self):
        self.assertIn('UniQuery-RAG', client.get('/').text)
