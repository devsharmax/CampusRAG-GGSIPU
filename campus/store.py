"""SQL is authoritative. Every change of public state invalidates the index."""

import calendar
import json
from zoneinfo import ZoneInfo
import os
import re
from datetime import date, datetime, timezone
from hashlib import sha256
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import (
    JSON,
    Column,
    Integer,
    MetaData,
    String,
    Table,
    create_engine,
    insert,
    select,
    text,
    update,
)

from retrieval import DATA, NOTICES

from .models import HOME
from .automatic import automatic_document

SCOPE = json.loads((DATA / "scope.json").read_text())
SEEDS = [{**d, **SCOPE[d["id"]]} for d in NOTICES]
schema = MetaData()
records = Table(
    "records",
    schema,
    Column("key", String, primary_key=True),
    Column("value", JSON, nullable=False),
)
revisions = Table(
    "revisions",
    schema,
    Column("id", Integer, primary_key=True),
    Column("key", String),
    Column("at", String),
    Column("value", JSON),
)
runs = Table(
    "runs",
    schema,
    Column("id", Integer, primary_key=True),
    Column("at", String),
    Column("value", JSON),
)


def now():
    return datetime.now(timezone.utc).isoformat()


def official(url):
    u = urlsplit(url)
    return (
        u.scheme == "https"
        and u.netloc == "www.ipu.ac.in"
        and not u.query
        and not u.fragment
        and ".." not in u.path
        and re.fullmatch(r"/[a-zA-Z0-9/._() -]+\.pdf", u.path, re.I) is not None
    )


class Passage(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    page: int = Field(ge=1)
    summary: str = Field(min_length=4, max_length=1200)


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: str
    sha256: str
    issued: date
    label: str = Field(min_length=4, max_length=200)
    category: Literal["Admissions", "Exams", "Campus", "Events"]
    keywords: str = Field(min_length=2, max_length=300)
    passages: list[Passage] = Field(min_length=1, max_length=40)
    department: str = ""
    course: str = ""
    semesters: list[int] = []
    year: str = ""
    events: list[date] = []
    deadlines: list[date] = []
    supersedes: list[str] = []
    passage_terms: dict[str, list[str]] = {}
    date_rows: dict[str, list[int]] = {}


def india_today():
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


def active_upload(uploaded, today):
    start = date.fromisoformat(uploaded)
    year, month = divmod(start.month + 1, 12)
    year += start.year
    month += 1
    end = date(year, month, min(start.day, calendar.monthrange(year, month)[1]))
    return start <= today < end


def retry_sheet(row):
    return bool(
        row.get("status") == "pending"
        and not row.get("related")
        and not row.get("reviewed")
        and row.get("parser_version") != "grid2"
        and re.search(r"date[ -]*sheet|time[ -]*table", row["doc"]["original"], re.I)
    )


class Store:
    def __init__(self, url=None):
        HOME.mkdir(parents=True, exist_ok=True)
        url = (
            url or os.getenv("DATABASE_URL") or "sqlite:///" + str(HOME / "catalog.db")
        )
        options = {}
        hosted = os.getenv("CAMPUS_HOSTED") == "1"
        if hosted:
            from sqlalchemy.engine import make_url

            url = make_url(url)
            if url.get_backend_name() not in ("postgres", "postgresql"):
                raise ValueError("Hosted mode requires a PostgreSQL DATABASE_URL")
            url = url.set(drivername="postgresql+psycopg")
            options = dict(
                pool_size=3,
                max_overflow=1,
                pool_recycle=240,
                connect_args={
                    "sslmode": "require",
                    "connect_timeout": 10,
                    "prepare_threshold": None,
                },
            )
        self.db = create_engine(url, pool_pre_ping=True, **options)
        with self.db.begin() as c:
            self.lock(c)
            if hosted:
                c.execute(text("CREATE SCHEMA IF NOT EXISTS campusrag"))
                self.db = self.db.execution_options(
                    schema_translate_map={None: "campusrag"}
                )
                c.execution_options(schema_translate_map={None: "campusrag"})
            schema.create_all(c)
            for d in SEEDS:
                current = self.get(c, d["id"])
                if (
                    current
                    and current["status"] == "approved"
                    and "reviewed" not in current
                    and current["doc"].get("sha256") == d["sha256"]
                    and current["doc"] != d
                ):
                    self.write(c, d["id"], {**current, "doc": d})
                if current is None:
                    self.write(
                        c, d["id"], {"status": "approved", "doc": d, "seen": None}
                    )

    def lock(self, c):
        if c.dialect.name == "postgresql":
            c.execute(text("SELECT pg_advisory_xact_lock(78816355)"))
        elif c.dialect.name == "sqlite":
            c.exec_driver_sql("BEGIN IMMEDIATE")

    def get(self, c, key):
        return c.scalar(select(records.c.value).where(records.c.key == key))

    def write(self, c, key, obj):
        if self.get(c, key) is None:
            c.execute(insert(records).values(key=key, value=obj))
        else:
            c.execute(update(records).where(records.c.key == key).values(value=obj))
        c.execute(insert(revisions).values(key=key, at=now(), value=obj))

    def rows(self):
        with self.db.connect() as c:
            return list(c.scalars(select(records.c.value)))

    def public(self):
        with self.db.connect() as c:
            docs = list(
                c.scalars(
                    select(records.c.value["doc"])
                    .where(records.c.value["status"].as_string() == "approved")
                    .order_by(records.c.key)
                )
            )
        if os.getenv("CAMPUS_ROLLING") == "1":
            today = india_today()
            docs = [d for d in docs if active_upload(d["uploaded"], today)]
        return sorted(docs, key=lambda d: d["uploaded"], reverse=True)

    def log(self, obj):
        with self.db.begin() as c:
            c.execute(insert(runs).values(at=now(), value=obj))

    def last(self):
        with self.db.connect() as c:
            row = (
                c.execute(select(runs).order_by(runs.c.id.desc()).limit(1))
                .mappings()
                .first()
            )
            return dict(row) if row else None

    def stage(self, meta, digest, pages, headers, *, automatic=False):
        with self.db.begin() as c:
            self.lock(c)
            row = self.get(c, meta["id"])
            if row and row["status"] == "listed":
                row = None
            if row and row["doc"]["url"] != meta["url"]:
                raise ValueError("ID collision")
            if row and row["status"] in ("withdrawn", "superseded", "conflict"):
                return "blocked"
            if (
                row
                and row["status"] != "missing"
                and all(
                    row["doc"].get(k) == v
                    for k, v in {**meta, "sha256": digest}.items()
                    if k not in ("listings", "category")
                )
            ):
                if automatic and retry_sheet(row) and pages:
                    public = automatic_document(row["doc"], pages)
                    updated = {
                        **row,
                        "pages": pages,
                        "parser_version": "grid2",
                        "seen": now(),
                        "headers": headers,
                    }
                    if public:
                        updated.update(doc=public, status="approved", indexed_at=now())
                    self.write(c, meta["id"], updated)
                    return "indexed" if public else "pending"
                self.touch(c, meta["id"], row, headers)
                return "unchanged"
            # Different URLs can point to one PDF or to conflicting revisions.
            # Do not infer a replacement solely from recency.
            related = {}
            for other in list(c.scalars(select(records.c.value))):
                other_doc = other["doc"]
                if other_doc["id"] == meta["id"]:
                    continue
                if other_doc.get("sha256") == digest:
                    related[other_doc["id"]] = "same PDF"
                elif (
                    other_doc["original"].casefold() == meta["original"].casefold()
                    and other["status"] == "approved"
                ):
                    related[other_doc["id"]] = "same title, changed file"
                    self.write(
                        c,
                        other_doc["id"],
                        {**other, "status": "conflict", "candidate": meta["id"]},
                    )
            obj = {
                "related": related,
                "parser_version": "grid2" if automatic else None,
                "doc": {**meta, "sha256": digest},
                "pages": pages,
                "status": "pending",
                "seen": now(),
                "headers": headers,
            }
            # Never override a previous manual decision, conflict or duplicate.
            # The extracted pages, digest and searchable revision commit together.
            if (
                automatic
                and not related
                and (row is None or row["doc"].get("automatic"))
            ):
                public = automatic_document(obj["doc"], pages)
                if public:
                    self.write(
                        c,
                        meta["id"],
                        {
                            **obj,
                            "doc": public,
                            "status": "approved",
                            "indexed_at": now(),
                        },
                    )
                    return "indexed"
            self.write(c, meta["id"], obj)
            return "pending"

    def touch(self, c, key, row, headers):
        c.execute(
            update(records)
            .where(records.c.key == key)
            .values(value={**row, "seen": now(), "headers": headers})
        )

    def block(self, key, status):
        if status not in ("missing", "withdrawn", "conflict", "superseded"):
            raise ValueError(status)
        with self.db.begin() as c:
            self.lock(c)
            row = self.get(c, key)
            if not row:
                raise KeyError(key)
            if status == "missing" and row["status"] not in ("approved", "pending"):
                return
            self.write(c, key, {**row, "status": status})

    def publish(self, review):
        with self.db.begin() as c:
            self.lock(c)
            row = self.get(c, review.id)
            if not row or row["status"] != "pending":
                raise ValueError("Expected pending record")
            d = row["doc"]
            if (
                not official(d["url"])
                or review.sha256 != d["sha256"]
                or review.issued > date.fromisoformat(d["uploaded"])
            ):
                raise ValueError("Verify source, date and digest")
            if any(p.page > len(row["pages"]) for p in review.passages):
                raise ValueError("Invalid PDF page")
            tagged = {day.isoformat() for day in review.events + review.deadlines}
            if (review.date_rows or len(review.passages) > 1 and tagged) and (
                set(review.date_rows) != tagged
                or any(
                    not ids or any(i < 0 or i >= len(review.passages) for i in ids)
                    for ids in review.date_rows.values()
                )
            ):
                raise ValueError(
                    "Tag every event and deadline with zero-based passage indexes"
                )
            for key, reason in row.get("related", {}).items():
                if (
                    reason == "same PDF"
                    and self.get(c, key)["status"] == "approved"
                    and key not in review.supersedes
                ):
                    raise ValueError("This PDF is already approved under another URL")
            for old in review.supersedes:
                previous = self.get(c, old)
                if not previous or old == review.id:
                    raise ValueError("Invalid supersession")
                self.write(
                    c,
                    old,
                    {**previous, "status": "superseded", "replacement": review.id},
                )
            doc = {**d, **review.model_dump(mode="json")}
            self.write(
                c,
                review.id,
                {**row, "doc": doc, "status": "approved", "reviewed": now()},
            )


def generation(docs):
    return sha256(json.dumps(docs, sort_keys=True).encode()).hexdigest()[:20]
