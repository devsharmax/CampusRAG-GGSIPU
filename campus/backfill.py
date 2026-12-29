"""Bounded catch-up run with a single rate-limited downloader and isolated PDF workers."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import logging
import os
import re
import httpx
from sqlalchemy import delete, insert
from .cloud_sync import post
from .ingest import Client, AGENT, SKIP, extract
from .store import Store, records, official, active_upload, india_today


def process(path, archived):
    pages = extract(path)
    if path.stem not in archived:
        if post("pdf", content=path.read_bytes())["digest"] != path.stem:
            raise ValueError("Archive mismatch")
    return pages


def priority(row):
    name = row["doc"]["original"]
    return (
        not bool(re.search(r"b[ .-]*tech.*CSE", name, re.I)),
        not bool(re.search(r"date[ -]*sheet", name, re.I)),
        row["doc"]["id"],
    )


def main():
    os.environ["CAMPUS_ROLLING"] = "1"
    snap = post("snapshot")
    queue = sorted(
        [
            row
            for row in snap["rows"]
            if row["status"] == "listed"
            and official(row["doc"]["url"])
            and not SKIP.search(row["doc"]["original"])
        ],
        key=priority,
    )
    group = os.getenv("BULK_GROUP", "all")
    if group != "all":
        queue = [
            x
            for x in queue
            if (
                "sheets"
                if re.search(r"date[ -]*sheet", x["doc"]["original"], re.I)
                else "general"
            )
            == group
        ]
    print("Eligible:", len(queue), flush=True)
    with (
        httpx.Client(headers={"User-Agent": AGENT}, timeout=30) as http,
        ThreadPoolExecutor(max_workers=2) as workers,
    ):
        client = Client(http)
        for i in range(0, len(queue), 12):
            if i:
                snap = post("snapshot")
            before = {r["doc"]["id"]: r for r in snap["rows"]}
            report = dict(
                found=len(queue),
                downloaded=0,
                indexed=0,
                pending=0,
                errors=0,
                bulk=True,
                offset=i,
            )
            with TemporaryDirectory() as root:
                store = Store("sqlite:///" + str(Path(root) / "bulk.db"))
                with store.db.begin() as c:
                    c.execute(delete(records))
                    c.execute(
                        insert(records),
                        [dict(key=k, value=v) for k, v in before.items()],
                    )
                batch = []
                for row in queue[i : i + 12]:
                    m = row["doc"]
                    if before.get(m["id"], {}).get(
                        "status"
                    ) != "listed" or not active_upload(m["uploaded"], india_today()):
                        continue
                    try:
                        r = client.fetch(m["url"])
                        if not r.content.startswith(b"%PDF-"):
                            raise ValueError("invalid PDF")
                        digest = sha256(r.content).hexdigest()
                        path = Path(root) / (digest + ".pdf")
                        if not path.exists():
                            path.write_bytes(r.content)
                        batch.append(
                            (m, digest, workers.submit(process, path, snap["archived"]))
                        )
                        report["downloaded"] += 1
                    except Exception as exc:
                        logging.warning("%s: %s", m["id"], type(exc).__name__)
                        report["errors"] += 1
                for m, digest, job in batch:
                    try:
                        status = store.stage(
                            m, digest, job.result(), {}, automatic=True
                        )
                        report[status] = report.get(status, 0) + 1
                    except Exception as exc:
                        logging.warning("%s: %s", m["id"], type(exc).__name__)
                        report["errors"] += 1
                changed = [r for r in store.rows() if before.get(r["doc"]["id"]) != r]
                post(
                    "commit",
                    json=dict(base=snap["version"], updates=changed, report=report),
                )
                print(report, flush=True)
                store.db.dispose()


if __name__ == "__main__":
    main()
