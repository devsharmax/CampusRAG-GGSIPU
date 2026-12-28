"""Operator-only administration. No public mutation routes."""

import argparse
import json
from pathlib import Path

from .ingest import run
from .store import Review, Store


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "action",
        choices=[
            "sync",
            "schedule",
            "queue",
            "inspect",
            "draft",
            "approve",
            "withdraw",
            "conflict",
            "status",
            "reindex",
        ],
    )
    p.add_argument("value", nargs="?")
    p.add_argument("--limit", type=int, default=4)
    p.add_argument("--pages", type=int, default=1)
    p.add_argument("--hours", type=int, default=6)
    p.add_argument(
        "--auto-index",
        action="store_true",
        help="Make safe new page excerpts searchable immediately",
    )
    args = p.parse_args()
    store = Store()
    if args.action in ("sync", "schedule"):
        if not (1 <= args.limit <= 100 and 1 <= args.pages <= 10 and args.hours >= 1):
            p.error("Use 1–100 PDFs, 1–10 pages and at least one hour.")
        if args.action == "sync":
            if run(store, args.limit, args.pages, args.auto_index)["errors"]:
                raise SystemExit(1)
        else:
            from datetime import datetime, timezone

            from apscheduler.schedulers.blocking import BlockingScheduler

            scheduler = BlockingScheduler(timezone="UTC")
            scheduler.add_job(
                run,
                "interval",
                args=[store, args.limit, args.pages, args.auto_index],
                hours=args.hours,
                next_run_time=datetime.now(timezone.utc),
                max_instances=1,
                coalesce=True,
            )
            scheduler.start()
    elif args.action == "queue":
        for r in store.rows():
            if r["status"] != "approved":
                print(r["status"], r["doc"]["id"], r["doc"]["original"])
    elif args.action == "draft":
        row = next(
            (
                r
                for r in store.rows()
                if r["doc"]["id"] == args.value and r["status"] == "pending"
            ),
            None,
        )
        if not row:
            p.error("Choose an ID marked pending in the review queue")
        d = row["doc"]
        print(
            json.dumps(
                dict(
                    id=d["id"],
                    sha256=d["sha256"],
                    category=d["category"],
                    label=d["original"][:200],
                    issued="",
                    keywords="",
                    passages=[dict(page=1, summary="")],
                    course="",
                    department="",
                    year="",
                    semesters=[],
                    deadlines=[],
                    events=[],
                    date_rows={},
                    supersedes=[],
                ),
                indent=2,
                ensure_ascii=False,
            )
        )
    elif args.action == "inspect":
        row = next(r for r in store.rows() if r["doc"]["id"] == args.value)
        print(json.dumps(row, indent=2, ensure_ascii=False))
    elif args.action == "approve":
        store.publish(Review.model_validate_json(Path(args.value).read_bytes()))
    elif args.action in ("withdraw", "conflict"):
        store.block(
            args.value, "withdrawn" if args.action == "withdraw" else "conflict"
        )
    elif args.action == "reindex":
        from .engine import Service

        index = Service(store).get()
        print(index.version, index.mode, len(index.chunks))
    else:
        print(json.dumps({"approved": len(store.public()), "last": store.last()}))


if __name__ == "__main__":
    main()
