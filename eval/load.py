"""Bounded load check for a local UniQuery-RAG deployment only."""

from concurrent.futures import ThreadPoolExecutor
import json, time
from math import ceil
import httpx


def run():
    with httpx.Client(base_url="http://127.0.0.1:8317", timeout=30) as client:
        client.get("/health/ready").raise_for_status()

        def call(i):
            q = [
                "When is Diwali?",
                "MPO counselling venue",
                "When is the B.Arch exam?",
                "East campus gate timings",
                "ARD305",
            ][i % 5]
            t = time.perf_counter()
            r = client.post("/v1/ask", json=dict(question=q))
            return (
                r.status_code,
                len(r.json().get("claims", [])),
                time.perf_counter() - t,
            )

        with ThreadPoolExecutor(5) as pool:
            samples = list(pool.map(call, range(200)))
        ok = sorted(s for code, n, s in samples if code == 200 and n)
        print(
            json.dumps(
                dict(
                    total=len(samples),
                    concurrency=5,
                    answered=len(ok),
                    throttled=sum(code == 429 for code, _, _ in samples),
                    server_errors=sum(code >= 500 for code, _, _ in samples),
                    p95_ms=round(ok[ceil(0.95 * len(ok)) - 1] * 1000, 2)
                    if ok
                    else None,
                )
            )
        )
        if len(ok) != len(samples):
            raise SystemExit(1)


if __name__ == "__main__":
    run()
