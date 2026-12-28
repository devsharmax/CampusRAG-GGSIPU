# Running and reviewing CampusRAG

## Pick one database

Start with the [quick start](../README.md). For a host process, the default store is runtime/catalog.db. Docker Compose supplies PostgreSQL and a named state volume. Do all administration against the same database as the API. Commands here use the host environment unless prefixed by docker compose. In Compose, use `docker compose exec -T api python -m campus.cli status` in place of the corresponding host command. No mutation endpoint is exposed to students.

## Search window

The board, question service and notice API share the most recent 30 approved uploads, using ascending notice ID for same-day ties. The status command reports the number in that window. SQL retains records outside the window for review and later reinstatement. Withdrawing an entry can bring an older approved entry back into view. The standalone file only changes on rebuild. A sync stages changes and never publishes them on its own.

## Import and review

1. Recheck the [university disclaimer](https://www.ipu.ac.in/disclaimer.php), robots.txt, institutional authorization and retention terms before repeated collection. The four public feeds are enumerated in campus/ingest.py. Verify the admissions year before rollover. Never target logins or personal results. The collector rejects redirects, non-allowlisted PDF URLs, missing dates and several personal-record title patterns. Title matching cannot guarantee privacy.
2. Run a bounded import and inspect its counters. One page per feed and four attachment checks are the default. A listing error aborts before applying removals. A 404/410 at an attachment suppresses it. A missing link on a paginated page alone never withdraws a notice.

```bash
python -m campus.cli sync --pages 1 --limit 4
python -m campus.cli status
python -m campus.cli queue
```

3. Select a pending ID. Read its original PDF at the approved URL and inspect the recorded pages, table candidates, dates, digest and related documents. A local archive, when available, is stored at runtime/blobs/FILE_SHA256.pdf. Keep private PDFs, OCR and review drafts out of Git.

```bash
ID=pdf-50cfdb9b09fa3f3f0281
python -m campus.cli inspect "$ID"
python -m campus.cli draft "$ID" > runtime/review.json
```

The ID above is already approved in the bundled collection. It illustrates the reviewed [PES 901 date sheet](https://www.ipu.ac.in/Pubinfo2027/nt181226144902_827dd428a25d491a.pdf). Later listings may have moved it off the first page. Use a real ID returned by your own queue. For this file Tesseract misread PES 901 as PES 904. Visual inspection of the paper code on page one caught the error. See [the corrected draft](review-example.json) for a complete example.

4. Fill in the draft with a short label, verified ISO issue date, category, searchable keywords, minimal summaries and one-based PDF pages. Keep qualifications, exceptions, code and audience together. Only enter verified events and deadlines. In a multi-passage notice, map every date to **zero-based indexes into the passages list** under date_rows. For example the value for a date supported by the first and third summaries is [0, 2]. The optional passage_terms object maps page numbers to normalized search tokens. Leave unverified dates pending. Check for names, student IDs, contact details and unrelated instructions. Never paste raw OCR automatically.
5. For a verified replacement, add earlier notice IDs to supersedes. The SQL transaction retires those records and publishes the new one together. The collector flags same-title changed PDFs and withholds the old match. A reviewer must still identify cross-title conflicts, detect cancellations, and examine proposed versus final tables. Flag both sides of an unresolved conflict. A later date by itself is insufficient.
6. Approve the draft, then verify the public response and link. A changed digest, unverified host or invalid page reference rejects approval. The next search reloads the approved generation. An in-progress answer whose generation changed is discarded.

```bash
python -m campus.cli approve runtime/review.json
python -m campus.cli reindex
curl "http://127.0.0.1:8317/v1/notices/$ID"
```

For a Compose draft, copy the edited file with `docker compose cp runtime/review.json api:/tmp/review.json` after making the copy readable by the container's campus user, or create the file directly with `docker compose exec -T api sh -c 'umask 077; cat > /tmp/review.json' < runtime/review.json`. Then run `docker compose exec -T api python -m campus.cli approve /tmp/review.json`.

Use `python -m campus.cli withdraw ID` when a withdrawal is verified and `python -m campus.cli conflict ID` to suppress an unresolved case. A new approved replacement can supersede these IDs. Manual blocks are sticky. Resolve erroneous administrative decisions from reviewed SQL history or an isolated restore. Offline exports are immutable snapshots and cannot retract an already distributed copy.

## Schedule

The optional worker starts immediately and repeats the bounded run every six hours. Run only one scheduler per database. Do not use a public endpoint for administration.

```bash
docker compose --profile sync up -d worker
docker compose logs --tail 50 worker
docker compose stop worker
```

For local development use `python -m campus.cli schedule --hours 6 --pages 1 --limit 8`. The worker stages changes, without automatically publishing them. Batch size bounds network and OCR load. Increase page depth for historical backfills. Cached ETags and Last-Modified are used when available. Otherwise files are downloaded and compared by SHA-256. Files over 12 MB, encrypted documents and documents over 35 pages need separate review. OCR uses English Tesseract. Scanned tables remain page text with uncertain column alignment. Native text tables use PyMuPDF. Adjust thresholds only after sampling errors.

## Retrieval settings

The local process reads environment variables from the shell. Compose substitutes the variables declared in compose.yaml from the project .env. Additional settings need to be passed explicitly to a container. Keep secrets in a protected secret store for shared hosts.

|Setting|Meaning|
|---|---|
|CAMPUS_HOME|Directory for SQLite, model files, archives and optional Chroma data|
|DATABASE_URL|SQLAlchemy URL, e.g. postgresql+psycopg using a privately supplied DSN|
|RETRIEVAL_MODE|lexical, dense, hybrid or reranked. Hybrid is the Compose default.|
|VECTOR_BACKEND|exact, chroma or qdrant. Exact is appropriate for 48 short passages.|
|QDRANT_URL, QDRANT_KEY|Private Qdrant server and optional secret. Use TLS outside a trusted local network.|
|LLM_BASE_URL, LLM_MODEL, LLM_API_KEY|OpenAI-compatible endpoint including /v1, model identifier and optional server secret|
|USD_INPUT_MILLION, USD_OUTPUT_MILLION|Accounting inputs per million tokens. Default zero for local inference.|
|REQUESTS_PER_MINUTE|Per-worker client limit for question POSTs, default 60|
|APP_ENV|production disables the interactive Swagger page|

To try Chroma or Qdrant, run `python -m pip install -r requirements-vectors.txt` in the host virtual environment. Download the models first. Set VECTOR_BACKEND=chroma and run `python -m campus.cli reindex`. For migration, point QDRANT_URL at a private instance, switch the variable to qdrant and reindex from SQL. Compare the same questions against exact search. Switch back to exact on drift. Reads use generation-specific collections. Old generations require explicit retention management. The pilot retrieves all candidates to avoid filtering bias. Use server-side metadata filters and bounded ANN queries before scaling. Chroma persistence and an in-memory Qdrant client were tested locally. A networked Qdrant cluster was not tested.

### Optional local LLM

The default is extractive. To run with Ollama on the same host as the Python process, start the local Ollama server and use the following in a separate shell.

```bash
ollama pull qwen2.5:0.5b
export LLM_BASE_URL=http://127.0.0.1:11434/v1
export LLM_MODEL=qwen2.5:0.5b
python -m uvicorn api:app --host 127.0.0.1 --port 8317 --no-access-log
```

A local llama.cpp server with Qwen2.5-0.5B-Instruct Q4_K_M was exercised via the same /v1 interface. Inspect usage.engine in the API response. The generator produces a JSON list of evidence IDs, never unrestricted factual prose. Invalid output, unavailable models and incompatible response schemas trigger extractive fallback. The top evidence stays included. Date-window requests follow deterministic logic. Remote providers would receive questions and selected summaries, so approve privacy and cost terms before changing endpoints.

## Backup, recovery and monitoring

Run `sh infra/backup.sh` to save a PostgreSQL custom-format dump, PDF archive and checksums in runtime/backups/. Pause the worker first for a consistent snapshot. Copy to encrypted storage outside the deployment host. Run `sh infra/restore-check.sh runtime/backups/TIMESTAMP` to verify checksums, list the tar archive and restore the dump into a temporary database. The test drops only its own scratch database. The pilot exercise used the 11 seeded rows and no archived attachments in the Compose volume.

For recovery, create new empty volumes and an isolated PostgreSQL database. Restore the dump using pg_restore --exit-on-error, inspect the archive before extracting it into CAMPUS_HOME, rebuild models and indexes, test citations and compare counts before switching traffic. Retain the old deployment until rollback is no longer needed. For SQLite use the SQLite backup API and copy blobs with writes paused.

Monitor /health/ready, the CLI status timestamp, worker error counts, pending queue length, unavailable answers, p95 latency, token totals and estimated cost. Alert on a failed ingest or a lag exceeding twice the configured interval. Do not treat an old upload date as a last-sync time. The service emits structured JSON messages, and a monitoring service must be configured separately.

## Delivery and security boundary

The Actions workflow checks the code, tests the UI, benchmarks retrieval and builds the container. Version tags beginning with v also request a GHCR image push tagged by commit SHA. A tag is a separate release action. There is no automatic public deployment. For a private pilot on a host with Docker, follow the README quick start, keep port 8317 on loopback and terminate TLS at a trusted proxy. Restrict origin access and configure trusted client IP forwarding. Add organizational authentication, a non-superuser DB role, network egress restrictions, read-only API storage, parser isolation, dependency auditing, monitoring and off-host restores before broad access. The local Compose database uses a single bootstrap role for simplicity. The child process applies limits on Linux but does not constitute a security sandbox.

Review [PyMuPDF licensing](https://pymupdf.readthedocs.io/en/latest/about.html), [MiniLM](https://huggingface.co/Xenova/all-MiniLM-L6-v2) and the [cross-encoder](https://huggingface.co/Xenova/ms-marco-MiniLM-L-6-v2). Verify rights before deploying or redistributing. Host model files outside Git. On constrained machines, the SQLite development setup avoids Docker layer duplication.
