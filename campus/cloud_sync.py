"""Reconcile the private snapshot on a fresh Actions runner using its short-lived identity."""

import os
import tempfile
from pathlib import Path

import httpx
from sqlalchemy import delete, insert

from .ingest import run, HOME
from .store import Store, records

URL = "https://jdsjuzwhywgilauogmnw.supabase.co/functions/v1/campus-sync"
AUDIENCE = "campusrag-notices-jdsjuzwhywgilauogmnw"


def post(op, **kwargs):
    token = httpx.get(
        os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&audience=" + AUDIENCE,
        headers={
            "Authorization": "Bearer " + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"]
        },
        timeout=20,
    )
    token.raise_for_status()
    response = httpx.post(
        URL,
        params={"op": op},
        headers={"Authorization": "Bearer " + token.json()["value"]},
        timeout=90,
        **kwargs,
    )
    response.raise_for_status()
    return response.json()


def main():
    os.environ["CAMPUS_ROLLING"] = "1"
    snapshot = post("snapshot")
    before = {row["doc"]["id"]: row for row in snapshot["rows"]}
    with tempfile.TemporaryDirectory() as folder:
        store = Store("sqlite:///" + str(Path(folder) / "runner.db"))
        with store.db.begin() as c:
            c.execute(delete(records))
            if before:
                c.execute(
                    insert(records), [{"key": k, "value": v} for k, v in before.items()]
                )
        try:
            report = run(store, 16, 40, True)
        except Exception as exc:
            post(
                "commit",
                json={
                    "base": snapshot["version"],
                    "updates": [],
                    "report": {"errors": 1, "failure": type(exc).__name__},
                },
            )
            raise
        updates = [row for row in store.rows() if row != before.get(row["doc"]["id"])]
        links = [r["doc"] for r in updates if r["status"] == "listed"]
        updates = [r for r in updates if r["status"] != "listed"]
        if links:
            print(post("listings", json=links))
        for path in (HOME / "blobs").glob("*.pdf"):
            if path.stem in snapshot.get("archived", []):
                continue
            result = post("pdf", content=path.read_bytes())
            if result["digest"] != path.stem:
                raise ValueError("Archive digest mismatch")
        print(
            post(
                "commit",
                json={
                    "base": snapshot["version"],
                    "updates": updates,
                    "report": report,
                },
            )
        )
        if report["errors"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
