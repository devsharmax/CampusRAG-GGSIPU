"""Bounded public listing adapter. Only trusted operator commands can run this."""

import json
import logging
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote, urljoin
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from .archive import archive_pdf
from .store import HOME, SEEDS, official, retry_sheet

BASE = "https://www.ipu.ac.in/"
FEEDS = {
    "exam_datesheet.php": "Exams",
    "exam_notices.php": "Exams",
    "adm2026/adm2026notices.php": "Admissions",
    "notices.php": "Campus",
}
AGENT = "UniQuery-RAG/1.0"
SKIP = re.compile(
    r"enrol+ment|roll no|shortlist|viva voce|list of (?:applicants|candidates)|exempted candidates|placement drive|result of|duty chart|transfer/posting|oral examination/evaluation|interview for the post|status of application|withdrawal refund order|refund of balance fee|ph[.]?d[.]? notification|empanelment of|held in (?:january|february|march|april|may|june|july|august|september|october|november|december)",
    re.I,
)
KNOWN = {d["url"]: d["id"] for d in SEEDS}


def parse(html, listing, category, *, include_links=False):
    soup = BeautifulSoup(html, "html.parser")
    for row in soup.select("tr"):
        cells = row.find_all("td")
        if len(cells) < 2 or not (a := cells[0].find("a", href=True)):
            continue
        title = " ".join(a.stripped_strings)
        title = " ".join(title.split())
        url = unquote(urljoin(listing, a["href"].strip()))
        if not official(url) or not title or (not include_links and SKIP.search(title)):
            continue
        try:
            uploaded = (
                datetime.strptime(cells[1].get_text(strip=True), "%d-%m-%Y")
                .date()
                .isoformat()
            )
        except ValueError:
            continue
        yield dict(
            id=KNOWN.get(url, "pdf-" + sha256(url.encode()).hexdigest()[:20]),
            url=url,
            original=title,
            uploaded=uploaded,
            listings=[listing],
            category=category,
        )


class Client:
    def __init__(self, client):
        self.client = client
        self.last = 0
        self.delay = 1.5
        self.policy = RobotFileParser()
        r = self.fetch(BASE + "robots.txt", limit=512000, robots=True)
        if r.status_code == 404:
            self.policy.parse([])
        elif r.status_code == 200:
            self.policy.parse(r.text.splitlines())
        else:
            raise RuntimeError("Unable to confirm robots policy")
        self.delay = max(self.delay, self.policy.crawl_delay(AGENT) or 0)
        if rate := self.policy.request_rate(AGENT):
            self.delay = max(self.delay, rate.seconds / rate.requests)

    def fetch(self, url, headers=None, limit=12_000_000, robots=False):
        if robots and url != BASE + "robots.txt":
            raise ValueError("Invalid policy URL")
        if not url.startswith(BASE) or (
            not robots and not self.policy.can_fetch(AGENT, url)
        ):
            raise PermissionError("Disallowed URL")
        for attempt in range(3):
            time.sleep(max(0, self.last + self.delay - time.monotonic()))
            self.last = time.monotonic()
            try:
                with self.client.stream("GET", url, headers=headers or {}) as resp:
                    if resp.status_code in (429, 503) and attempt < 2:
                        delay = resp.headers.get("Retry-After", str(2 ** (attempt + 1)))
                        if not delay.isdigit() or int(delay) > 60:
                            resp.raise_for_status()
                        time.sleep(int(delay))
                        continue
                    if resp.status_code not in (200, 304, 404, 410):
                        resp.raise_for_status()
                    buf = bytearray()
                    for block in resp.iter_bytes(chunk_size=65536):
                        if len(buf) + len(block) > limit:
                            raise ValueError("Download too large")
                        buf.extend(block)
                    return httpx.Response(
                        resp.status_code,
                        content=bytes(buf),
                        headers={
                            k: v
                            for k, v in resp.headers.items()
                            if k in ("etag", "last-modified")
                        },
                    )
            except httpx.TransportError:
                if attempt == 2:
                    raise
                time.sleep(2**attempt)


def extract(file):
    env = {
        k: v
        for k, v in os.environ.items()
        if k in ("PATH", "SYSTEMROOT", "TESSDATA_PREFIX", "LANG", "CAMPUS_RAPID_OCR")
    }
    env["OPENBLAS_NUM_THREADS"] = "1"
    env["OMP_THREAD_LIMIT"] = "1"
    cmd = [sys.executable, "-I", str(Path(__file__).with_name("extract.py")), str(file)]
    env["OPENCV_FOR_THREADS_NUM"] = "1"
    try:
        output = subprocess.run(
            cmd, timeout=120, check=True, capture_output=True, env=env
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        if env.pop("CAMPUS_RAPID_OCR", None) != "1":
            raise
        logging.warning("Retrying PDF without optional OCR")
        output = subprocess.run(
            cmd, timeout=120, check=True, capture_output=True, env=env
        )
    return json.loads(output.stdout)


def sync(store, client, limit=4, pages=1, *, automatic=False):
    totals = dict(
        found=0,
        downloaded=0,
        indexed=0,
        pending=0,
        unchanged=0,
        blocked=0,
        missing=0,
        errors=0,
    )
    links = {}
    from .store import active_upload, india_today

    today = india_today()
    rolling = os.getenv("CAMPUS_ROLLING") == "1"
    for feed, category in FEEDS.items():
        listing = BASE + feed
        for page in range(1, pages + 1):
            url = listing + (f"?page={page}&limit=25" if page > 1 else "")
            r = client.fetch(url, limit=2500000)
            if r.status_code != 200:
                raise ValueError("Listing unavailable")
            rows = list(parse(r.text, listing, category, include_links=rolling))
            if not rows:
                raise ValueError("No parsed notice rows")
            if rolling and all(
                not active_upload(m["uploaded"], today)
                and m["uploaded"] < today.isoformat()
                for m in rows
            ):
                break
            for meta in rows:
                if rolling and not active_upload(meta["uploaded"], today):
                    continue
                if meta["url"] in links:
                    previous = links[meta["url"]]
                    if listing not in previous["listings"]:
                        previous["listings"].append(listing)
                else:
                    links[meta["url"]] = meta
            if not re.search(
                r"\?page=" + str(page + 1) + r"&(?:amp;)?limit=25", r.text
            ):
                break
    totals["found"] = len(links)
    archive = HOME / "blobs"
    archive.mkdir(parents=True, exist_ok=True)
    old = {r["doc"]["url"]: r for r in store.rows()}
    # Cycle through older known attachments even if the source has paginated them away.
    if rolling:
        from .store import records
        from sqlalchemy import insert

        additions = [
            {"key": m["id"], "value": {"doc": m, "status": "listed", "seen": None}}
            for m in links.values()
            if m["url"] not in old
        ]
        if additions:
            with store.db.begin() as c:
                c.execute(insert(records), additions)
    queue = [m for m in links.values() if not SKIP.search(m["original"])]
    for url, row in old.items():
        if (
            url not in links
            and row["status"] == "approved"
            and official(url)
            and (not rolling or active_upload(row["doc"]["uploaded"], today))
        ):
            queue.append(
                {
                    k: row["doc"][k]
                    for k in (
                        "id",
                        "url",
                        "original",
                        "uploaded",
                        "listings",
                        "category",
                    )
                }
            )
    # At least one slot for revalidation if there is prior data.
    fresh = sorted(
        (
            m
            for m in queue
            if m["url"] not in old or old[m["url"]]["status"] == "listed"
        ),
        key=lambda m: m["uploaded"],
        reverse=True,
    )
    known = sorted(
        (
            m
            for m in queue
            if m["url"] in old
            and old[m["url"]]["status"] in ("approved", "pending", "missing")
        ),
        key=lambda m: old[m["url"]].get("seen") or "",
    )
    selected = fresh[: max(1, limit - 2 if rolling else limit // 2)]
    selected = (selected + known + fresh[len(selected) :])[:limit]
    if rolling and automatic and limit >= 4:
        # Reserve two slots so repeated large/invalid downloads cannot starve retries.
        retries = [m for m in known if retry_sheet(old[m["url"]])][:2]
        selected = [m for m in selected if m not in retries][
            : limit - len(retries)
        ] + retries
    for m in selected:
        prior = old.get(m["url"], {})
        if prior.get("status") == "listed":
            prior = {}
        if prior.get("status") == "missing":
            prior["headers"] = {}
        try:
            retry = automatic and retry_sheet(prior)
            same = not retry and all(
                m[k] == prior.get("doc", {}).get(k) for k in ("original", "uploaded")
            )
            r = client.fetch(m["url"], headers=prior.get("headers", {}) if same else {})
            if r.status_code in (404, 410):
                if prior:
                    store.block(m["id"], "missing")
                totals["missing"] += 1
                continue
            if r.status_code == 304:
                totals[
                    store.stage(
                        m,
                        prior["doc"]["sha256"],
                        prior.get("pages", []),
                        prior.get("headers", {}),
                    )
                ] += 1
                continue
            if r.status_code != 200 or not r.content.startswith(b"%PDF-"):
                raise ValueError("Not a PDF")
            digest = sha256(r.content).hexdigest()
            totals["downloaded"] += 1
            changed = digest != prior.get("doc", {}).get("sha256")
            if changed and prior.get("status") == "approved":
                store.block(m["id"], "missing")
            file = archive / (digest + ".pdf")
            if not file.exists() or sha256(file.read_bytes()).hexdigest() != digest:
                file.write_bytes(r.content)
            if changed:
                archive_pdf(r.content)
            metadata_changed = any(
                m[k] != prior.get("doc", {}).get(k) for k in ("original", "uploaded")
            )
            headers = {
                new: r.headers[k]
                for k, new in [
                    ("etag", "If-None-Match"),
                    ("last-modified", "If-Modified-Since"),
                ]
                if k in r.headers
            }
            parsed = prior.get("pages", [])
            if (
                changed
                or retry
                or (
                    (metadata_changed or prior.get("status") == "missing")
                    and not parsed
                )
            ):
                cache = archive / (digest + ".grid2.json")
                if not cache.exists():
                    cache.write_text(json.dumps(extract(file)))
                parsed = json.loads(cache.read_text())
            totals[store.stage(m, digest, parsed, headers, automatic=automatic)] += 1
        except Exception as exc:
            totals["errors"] += 1
            detail = type(exc).__name__
            if isinstance(exc, subprocess.CalledProcessError):
                detail += f" worker exit {exc.returncode}"
                if b"Encrypted or oversized PDF" in (exc.stderr or b""):
                    detail += " encrypted or over 35 pages"
            if isinstance(exc, ValueError) and str(exc) in {
                "Download too large",
                "Not a PDF",
            }:
                detail += " " + str(exc)
            logging.warning(json.dumps({"document": m["id"], "error": detail}))
    return totals


def run(store, limit, pages, automatic=False):
    try:
        with httpx.Client(
            headers={"User-Agent": AGENT}, timeout=25, follow_redirects=False
        ) as h:
            report = sync(store, Client(h), limit, pages, automatic=automatic)
    except Exception as exc:
        store.log({"errors": 1, "failure": type(exc).__name__})
        raise
    store.log(report)
    print(json.dumps(report), flush=True)
    return report
