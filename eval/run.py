"""Reference checks, not an LLM judge. Never mutates the operational DB."""

import json
import math
import statistics
import time
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from campus.engine import Service
from campus.store import Store

HERE = Path(__file__).resolve().parent
cases = json.loads((HERE / "cases.json").read_text())


def mean(seq):
    return round(statistics.mean(seq), 4) if seq else None


def run():
    with TemporaryDirectory() as directory:
        st = Store("sqlite:///" + str(Path(directory) / "eval.db"))
        service = Service(st)
        service.mode = "hybrid"
        idx = service.get()
        report = {
            "generation": idx.version,
            "question_count": len(cases),
            "ranking": {},
        }
        for mode in ["lexical", "dense", "hybrid", "reranked"]:
            ranks = []
            times = []
            for q, target, _, _ in cases:
                if not target:
                    continue
                start = time.perf_counter()
                ids = [d["id"] for d, i in idx.search(q, {}, mode=mode, raw=True)]
                times.append(1000 * (time.perf_counter() - start))
                ranks.append(ids.index(target) + 1 if target in ids else 999)
            report["ranking"][mode] = {
                "precision@5": mean([float(r <= 5) / 5 for r in ranks]),
                "recall@5": mean([int(r <= 5) for r in ranks]),
                "MRR": mean([1 / r if r < 999 else 0 for r in ranks]),
                "NDCG@5": mean([1 / math.log2(r + 1) if r <= 5 else 0 for r in ranks]),
                "median_ms": round(statistics.median(times), 2),
            }
        report["chunk_sweep"] = {}
        for size, overlap in [(40, 8), (80, 0), (120, 18)]:
            from campus.engine import Index

            trial = Index(idx.docs, size=size, overlap=overlap)
            report["chunk_sweep"][f"{size}/{overlap}"] = {
                "count": len(trial.chunks),
                "top1": mean(
                    [
                        int(
                            next(
                                (d["id"] for d, i in trial.search(q, {}, raw=True)),
                                None,
                            )
                            == key
                        )
                        for q, key, *_ in cases
                        if key
                    ]
                ),
            }
        supported = []
        negative = []
        citation = []
        verbatim = []
        precision = []
        recall = []
        latency = []
        cost = []
        failures = []
        for q, target, page, expected in cases:
            start = time.perf_counter()
            ans = service.ask(q, {})
            latency.append((time.perf_counter() - start) * 1000)
            cost.append(ans.get("usage", {}).get("cost_usd", 0))
            if target:
                found = any(
                    c["source_id"] == target
                    and c["page"] == page
                    and expected in c["text"]
                    for c in ans["claims"]
                )
                supported.append(int(found))
                recall.append(int(any(s["id"] == target for s in ans["sources"])))
                if not found:
                    failures.append(q)
            else:
                negative.append(int(not ans["claims"]))
                if ans["claims"]:
                    failures.append(q)
            for doc in ans["sources"]:
                precision.append(int(doc["id"] == target))
            for c in ans["claims"]:
                doc = next(d for d in idx.docs if d["id"] == c["source_id"])
                citation.append(
                    int(
                        doc["id"] == target
                        and c["page"] == page
                        and c["url"] == doc["url"] + "#page=" + str(page)
                    )
                )
                verbatim.append(
                    int(
                        any(
                            p["summary"] == c["text"] and p["page"] == c["page"]
                            for p in doc["passages"]
                        )
                    )
                )
        temporal = [
            ("tomorrow", "2026-12-28", "usbas"),
            ("today", "2026-12-21", "mpo"),
            ("next week", "2027-01-01", "usar"),
            ("today", "2030-01-01", None),
        ]

        def temporal_ok(q, day, key):
            ids = [d["id"] for d, i in idx.search(q, {}, day=date.fromisoformat(day))]
            return int(key in ids if key else not ids)

        report["policy"] = {
            "reference_hit": mean(supported),
            "safe_abstention": mean(negative),
            "context_precision": mean(precision),
            "context_recall": mean(recall),
            "citation_target_page": mean(citation),
            "verbatim_reviewed_claim": mean(verbatim),
            "temporal_case_hit": mean([temporal_ok(*x) for x in temporal]),
            "median_ms": round(statistics.median(latency), 2),
            "p95_ms": round(sorted(latency)[math.ceil(0.95 * len(latency)) - 1], 2),
            "usd_per_query": mean(cost),
            "failures": failures,
        }
        st.db.dispose()
        return report


if __name__ == "__main__":
    report = run()
    print(json.dumps(report, indent=2))
    (HERE / "results.json").write_text(json.dumps(report, indent=2) + "\n")
