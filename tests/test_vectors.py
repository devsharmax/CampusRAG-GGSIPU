"""Run with requirements-vectors.txt and downloaded weights."""

import os
import unittest
from importlib.util import find_spec
from unittest.mock import patch
from campus.engine import Index
from campus.store import SEEDS
from campus.models import ENC, paths


@unittest.skipUnless(paths(ENC)[0].exists(), "download models first")
class VectorIntegration(unittest.TestCase):
    @unittest.skipUnless(find_spec("chromadb"), "optional Chroma")
    def test_chroma(self):
        index = Index(SEEDS, backend="chroma")
        self.assertEqual(index.search("USAR BTech", {})[0][0]["id"], "usar")

    @unittest.skipUnless(find_spec("qdrant_client"), "optional Qdrant")
    def test_qdrant_local(self):
        import qdrant_client

        db = qdrant_client.QdrantClient(":memory:")
        with (
            patch.dict(os.environ, QDRANT_URL="http://localhost:6333"),
            patch.object(qdrant_client, "QdrantClient", return_value=db),
        ):
            index = Index(SEEDS, backend="qdrant")
            self.assertEqual(index.search("B.Arch exam", {})[0][0]["id"], "barch")
        db.close()
