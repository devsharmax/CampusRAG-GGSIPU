"""Optional CPU benchmark on the same fixed, answerable page references."""

import json
from pathlib import Path
from time import perf_counter
from statistics import median

import numpy as np

from campus.store import SEEDS
from campus.vectors import predict
from campus.models import RANK


def compare(encode, rank):
    corpus = [
        (d["id"], p["page"], d["label"] + " — " + p["summary"])
        for d in SEEDS
        for p in d["passages"]
    ]
    cases = [
        c
        for c in json.loads(Path(__file__).with_name("cases.json").read_text())
        if c[1]
    ]
    texts = [r[2] for r in corpus]
    started = perf_counter()
    vectors = encode(texts, False)
    build = perf_counter() - started
    hits = []
    for q, doc, page, _ in cases:
        start = perf_counter()
        top = np.argsort(-(vectors @ encode([q], True)[0]))[:10]
        ranked = top[
            np.argsort(-np.asarray(rank([(q, texts[i]) for i in top])).reshape(-1))
        ]
        hits.append(
            (
                corpus[top[0]][:2] == (doc, page),
                corpus[ranked[0]][:2] == (doc, page),
                perf_counter() - start,
            )
        )
    return dict(
        cases=len(hits),
        dense_top1=sum(h[0] for h in hits),
        reranked_top1=sum(h[1] for h in hits),
        median_ms=round(median(h[2] for h in hits) * 1000),
        build_s=round(build, 2),
    )


def main():
    import sys

    print(
        "MiniLM",
        compare(lambda t, q: predict(t), lambda pairs: predict(pairs, RANK)),
        flush=True,
    )
    if "--baseline" in sys.argv:
        return
    from sentence_transformers import CrossEncoder, SentenceTransformer

    enc = SentenceTransformer(
        "BAAI/bge-small-en-v1.5", device="cpu", trust_remote_code=False
    )
    rank = CrossEncoder("BAAI/bge-reranker-base", device="cpu", trust_remote_code=False)

    def encode(texts, query):
        prefix = (
            "Represent this sentence for searching relevant passages: " if query else ""
        )
        return enc.encode(
            [prefix + t for t in texts],
            normalize_embeddings=True,
            show_progress_bar=False,
        )

    print(
        "BGE",
        compare(encode, lambda pairs: rank.predict(pairs, show_progress_bar=False)),
    )


if __name__ == "__main__":
    main()
