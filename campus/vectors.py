"""CPU sentence embeddings and optional approximate vector stores."""

import os
from functools import lru_cache

import numpy as np

from .models import ENC, FILES, HOME, paths, verify


@lru_cache(maxsize=2)
def model(name):
    import onnxruntime as ort
    from tokenizers import Tokenizer

    files = paths(name)
    if not all(verify(p, s) for p, s in zip(files, FILES[name])):
        raise RuntimeError("Run python -m campus.models")
    tok = Tokenizer.from_file(str(files[1]))
    tok.enable_truncation(max_length=256 if name == ENC else 512)
    tok.enable_padding()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    opts.inter_op_num_threads = 1
    return tok, ort.InferenceSession(
        str(files[0]), sess_options=opts, providers=["CPUExecutionProvider"]
    )


def predict(texts, name=ENC):
    tok, session = model(name)
    out = []
    for start in range(0, len(texts), 16):
        batch = tok.encode_batch(texts[start : start + 16])
        args = {
            k: np.array([getattr(x, v) for x in batch], dtype=np.int64)
            for k, v in [
                ("input_ids", "ids"),
                ("attention_mask", "attention_mask"),
                ("token_type_ids", "type_ids"),
            ]
        }
        y = session.run(None, args)[0]
        if name == ENC:
            mask = args["attention_mask"][:, :, None].astype("float32")
            y = (y * mask).sum(axis=1) / mask.sum(axis=1)
            y /= np.maximum(np.linalg.norm(y, axis=1, keepdims=True), 1e-9)
        else:
            y = y[:, 0]
        out.append(y)
    return np.concatenate(out)


def windows(text, size=120, overlap=18):
    if not 0 <= overlap < size:
        raise ValueError("Overlap must be smaller than size")
    words = text.split()
    for i in range(0, len(words), size - overlap):
        yield " ".join(words[i : i + size])
        if i + size >= len(words):
            break


class Vectors:
    def __init__(self, texts, version, backend):
        self.backend = backend
        self.n = len(texts)
        name = "gg_" + version
        self.matrix = predict(texts)
        if backend == "chroma":
            import chromadb
            from chromadb.config import Settings

            client = chromadb.PersistentClient(
                path=str(HOME / "chroma"), settings=Settings(anonymized_telemetry=False)
            )
            self.db = client.get_or_create_collection(
                name, metadata={"hnsw:space": "cosine"}, embedding_function=None
            )
            if self.db.count() != self.n:
                self.db.upsert(
                    ids=list(map(str, range(self.n))),
                    embeddings=self.matrix.tolist(),
                    metadatas=[
                        {"generation": version, "ordinal": i} for i in range(self.n)
                    ],
                )
        elif backend == "qdrant":
            from qdrant_client import QdrantClient
            from qdrant_client import models as m

            self.db = QdrantClient(
                url=os.environ["QDRANT_URL"],
                api_key=os.getenv("QDRANT_KEY"),
                timeout=15,
            )
            self.name = name
            if not self.db.collection_exists(name):
                self.db.create_collection(
                    name,
                    vectors_config=m.VectorParams(
                        size=self.matrix.shape[1], distance=m.Distance.COSINE
                    ),
                )
            if self.db.count(name, exact=True).count != self.n:
                self.db.upload_collection(
                    name,
                    vectors=self.matrix,
                    ids=list(range(self.n)),
                    payload=[
                        {"generation": version, "ordinal": i} for i in range(self.n)
                    ],
                    wait=True,
                )
        elif backend != "exact":
            raise ValueError("Unknown VECTOR_BACKEND")

    def search(self, query):
        q = predict([query])[0]
        # Retrieve all for the small pilot so metadata predicates cannot starve the candidate pool.
        if self.backend == "chroma":
            out = self.db.query(
                query_embeddings=[q.tolist()], n_results=self.n, include=["distances"]
            )
            return {int(k): 1 - v for k, v in zip(out["ids"][0], out["distances"][0])}
        if self.backend == "qdrant":
            return {
                int(p.id): p.score
                for p in self.db.query_points(
                    self.name, query=q.tolist(), limit=self.n
                ).points
            }
        return dict(enumerate((self.matrix @ q).tolist()))
