"""Read-only FastAPI surface. Administration is local to the worker."""

import json
import logging
import os
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from threading import Lock
from typing import Literal, Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from campus.engine import Service, scope
from campus.store import Store
from campus.generate import endpoint
from retrieval import ROOT, tokenize

app = FastAPI(
    title="UniQuery-RAG · GGSIPU",
    version="1.0",
    docs_url="/docs" if os.getenv("APP_ENV") != "production" else None,
    redoc_url=None,
)
if os.getenv("CAMPUS_HOSTED") == "1":
    from fastapi.middleware.cors import CORSMiddleware

    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"https://[a-z0-9-]+[.]vercel[.]app",
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
if os.getenv("CAMPUS_READER") == "1":
    from campus.reader import Reader

    db = Reader()
else:
    db = Store()
service = Service(db)
log = logging.getLogger("uvicorn.error")
guard = Lock()
requests = defaultdict(deque)
Category = Literal["All", "Exams", "Campus", "Admissions", "Events"]


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=1, max_length=500)
    category: Category = "All"
    department: str = Field("", max_length=80)
    course: str = Field("", max_length=80)
    semester: int | None = Field(None, ge=1, le=20)
    year: str = Field("", max_length=12)
    history: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(
        default_factory=list, max_length=6
    )
    previous_id: str | None = Field(None, max_length=80)


def allowed(key, now, limit):
    with guard:
        if len(requests) > 10000:
            for k in list(requests):
                if not requests[k] or requests[k][-1] <= now - 60:
                    del requests[k]
            if len(requests) > 10000 and key not in requests:
                return False
        q = requests[key]
        while q and q[0] <= now - 60:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


@app.middleware("http")
async def observe(request, call_next):
    start = time.monotonic()
    rid = uuid.uuid4().hex[:16]
    if request.method == "POST":
        length = request.headers.get("content-length", "")
        if not length.isdigit() or int(length) > 8192:
            return JSONResponse({"detail": "Request size limit"}, 413)
        if not allowed(
            request.client.host if request.client else "unknown",
            start,
            int(os.getenv("REQUESTS_PER_MINUTE", "60")),
        ):
            return JSONResponse(
                {"detail": "Please retry later"}, 429, headers={"Retry-After": "60"}
            )
    try:
        r = await call_next(request)
    except Exception as exc:
        log.error(json.dumps({"id": rid, "error": type(exc).__name__}))
        return JSONResponse({"detail": "Service unavailable", "request_id": rid}, 503)
    r.headers.update(
        {
            "X-Request-ID": rid,
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
            "X-Frame-Options": "DENY",
        }
    )
    log.info(
        json.dumps(
            {
                "id": rid,
                "status": r.status_code,
                "ms": round((time.monotonic() - start) * 1000, 2),
                "method": request.method,
            }
        )
    )
    return r


@app.get("/")
def home():
    return FileResponse(ROOT / "UniQuery-RAG.html")


@app.get("/health/live")
def live():
    return {"ok": True}


@app.get("/health/ready")
def ready():
    idx = service.get()
    if not idx.docs:
        raise HTTPException(503, "Empty catalog")
    return {
        "version": idx.version,
        "count": len(idx.docs),
        "mode": "hybrid" if getattr(db, "semantic_enabled", False) else idx.mode,
        "updated": max(d["uploaded"] for d in idx.docs),
        "collection": db.last(),
        "link_only_count": sum(1 for d in idx.docs if d.get("link_only")),
        "automatic_count": sum(1 for d in idx.docs if d.get("automatic")),
        "generation_configured": bool(endpoint()),
        "vector_store": idx.vectors.backend
        if idx.vectors
        else ("pgvector" if getattr(db, "semantic_enabled", False) else None),
    }


@app.get("/v1/notices")
def notices(
    q: str = Query("", max_length=200),
    category: Category = "All",
    department: str = "",
    course: str = "",
    semester: int | None = None,
    year: str = "",
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
):
    index = service.get()
    filters = dict(
        category=category,
        department=department,
        course=course,
        semester=semester,
        year=year,
    )
    terms = set(tokenize(q))
    return [
        d
        for d in index.docs
        if scope(d, filters) and terms.issubset(index.weights[d["id"]])
    ][offset : offset + limit]


@app.get("/v1/notices/{key}")
def document(key: str):
    for d in db.public():
        if d["id"] == key:
            return d
    raise HTTPException(404, "Notice unavailable")


@app.post("/v1/ask")
def ask(body: Question):
    start = time.monotonic()
    result = service.ask(
        body.question,
        body.model_dump(exclude={"question", "previous_id", "history"}),
        body.previous_id,
        history=body.history,
    )
    result["checked_at"] = datetime.now(timezone.utc).isoformat()
    log.info(
        json.dumps(
            {
                "event": "answer",
                "status": result["status"],
                "mode": result["mode"],
                "ms": round((time.monotonic() - start) * 1000, 2),
                **result.get("usage", {}),
            }
        )
    )
    return result


@app.post("/v1/ask/stream")
def stream(body: Question):
    def events():
        yield '{"event":"searching"}\n'
        try:
            result = ask(body)
            for item in result["claims"]:
                yield json.dumps({"event": "claim", "claim": item}) + "\n"
            yield json.dumps({"event": "done", "result": result}) + "\n"
        except Exception:
            yield '{"event":"error","detail":"Unable to verify the collection."}\n'

    return StreamingResponse(
        events(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
    )
