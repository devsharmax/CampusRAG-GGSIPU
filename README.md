# CampusRAG · GGSIPU

[Open CampusRAG](https://campusrag-ggsipu.vercel.app/) · [Public hosting and updates](docs/HOSTING.md)

A student-facing search and question-answering tool for Guru Gobind Singh Indraprastha University. Ask a question, inspect the cited page, then open the university PDF. This is an independent engineering project. The included collection contains **30 selected notices uploaded 9–25 December 2026**. It does not establish that a schedule is still in force. Check [GGSIPU](https://www.ipu.ac.in/) and the [university disclaimer](https://www.ipu.ac.in/disclaimer.php) before acting.

![CampusRAG chat interface](docs/server.png)

## Ask about the past 30 notices

Try **Show the past 30 notices**, **List all deadlines**, **Show all exam notices** or **When are the Ph.D. interviews?** Both builds return multiple source cards for these requests. For one paper, try **When is PES 901?** Select a source to check the upload date, issue date and cited PDF page.

The bundled [30-notice collection](docs/NOTICES.md) includes 48 reviewed passages. It covers student-facing notices from four public listings. The server shows the 30 most recently uploaded **approved** records, with ties ordered by ID. A newly approved recent upload moves an older record out of view. SQL retains its history. The standalone file keeps the bundled snapshot. A request for “latest notices” refers only to the active collection.

The server checks for new notices hourly. Some PDFs have only a few searchable pages. Check the linked original for missing details and confirm dates before making plans.

## Choose how to run it

|Mode|Start|Capabilities|
|---|---|---|
|Standalone|Open the downloaded **CampusRAG.html** in a browser|Embedded snapshot, local BM25 keyword search, saved notices and category filters. Internet needed for original PDFs.|
|Docker|Run the setup commands below|React, FastAPI, PostgreSQL, verified neural models, exact cosine + BM25 fusion, streaming, review CLI and hourly worker.|
|Local Python|Follow [development setup](#development-setup)|SQLite by default, optional PostgreSQL, Chroma, Qdrant and constrained LLM.|

### Docker quick start

Use Python 3.12, Git and Docker Compose v2. Run the commands from the checkout. First startup needs internet access for images, dependencies and roughly 45 MB of retrieval models and 469 MiB of generator weights. No paid API is required.

```bash
git clone https://github.com/devsharmax/CampusRAG-GGSIPU.git
cd CampusRAG-GGSIPU
python tools/configure.py
docker compose up -d --build
docker compose ps
```

Open [the app](http://127.0.0.1:8317/) or [Swagger](http://127.0.0.1:8317/docs). Check [readiness](http://127.0.0.1:8317/health/ready) while the models load. The setup script creates a local, ignored .env only when absent. Stop with `docker compose down`. Preserve the database and state volumes.

Try **When are the revised USAR B.Tech exams?** Verify both page references. Then ask **When is MBA counselling?** The MPO circular must not be substituted for MBA. Try **होली कब है?** for a supported Hindi query. Answers retain the English evidence. In the notice board, search AP-223, inspect the original and save the notice.

## How the server works

```mermaid
flowchart LR
  A[Four GGSIPU listings] --> B[Bounded HTTP worker]
  B --> C[PDF digest and extraction]
  C -->|Uncertain or sensitive| D[Review queue]
  C -->|Eligible pages| E
  D -->|approved pages only| E[(SQL revisions)]
  E --> F[BM25 and MiniLM]
  Q[Question and filters] --> G[Audience and date checks]
  G --> F
  F --> H[Rank fusion and optional cross-encoder]
  H --> J[Local generation or source excerpts]
  J --> K[Recheck revision and attach citations]
  K --> U[FastAPI stream to React]
```

**Answers.** Docker runs Qwen2.5 0.5B Instruct through a local llama.cpp API. It receives the question and passages from the matching document. The server checks the response against those passages and attaches citations from the database. Unsupported output or a model timeout triggers an extractive fallback. Lists and date ranges use deterministic rules. Generation checks are imperfect, so verify the cited page. See [operations](docs/OPERATIONS.md) for configuration.

**Updates.** On startup and every hour, the worker reads four university listings and checks up to eight PDFs. It archives downloads by digest and indexes eligible pages in PostgreSQL. Revisions, sensitive material and uncertain scans can require [manual review](docs/OPERATIONS.md). Search refreshes on the next request. The board checks for changes every minute. The host must stay running. Check the collection timestamp and errors at /health/ready.

**Privacy.** The app keeps the last 20 chats in tab memory. Theme, filters and saved IDs use local browser storage when available. Avoid entering personal data. Model calls go only to an explicitly configured endpoint. Logs use IDs, timings, counts and status codes. No private portal login or student results are required.

## Development setup

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m campus.models
python -m uvicorn api:app --host 127.0.0.1 --port 8317 --no-access-log
```

PowerShell activation is `.venv\Scripts\Activate.ps1`. Install the Tesseract CLI with English data for scans, or use Docker. Skipping the model command selects lexical search when no encoder is present. The standalone file is bundled. Node 22.12+ is needed only for rebuilding and JS tests.

```bash
cd web
npm ci
npm test
npm run build
cd ..
python -m unittest discover -s tests -v
python -m eval.run
python -m pip install playwright
python -m playwright install chromium
python tests/browser.py
```

Browser tests expect an unmodified seed database on localhost port 8317. The optional backend tests use `pip install -r requirements-vectors.txt`. Keep test databases separate from your operating database. The evaluation harness uses its own temporary SQL database. The extracted standalone HTML always uses the versioned files in data/, independent of DB updates.

## API examples

```bash
curl http://127.0.0.1:8317/health/ready
curl 'http://127.0.0.1:8317/v1/notices?category=Exams&semester=5'
curl -H 'Content-Type: application/json' -d '{"question":"Show the past 30 notices"}' http://127.0.0.1:8317/v1/ask
curl -N -H 'Content-Type: application/json' -d '{"question":"What documents are required?","previous_id":"usbas"}' http://127.0.0.1:8317/v1/ask/stream
```

|Route|Contract|
|---|---|
|GET /health/live, /health/ready|Process check, then generation ID, approved count, latest upload date and last collection result. Readiness does not imply freshness.|
|GET /v1/notices, /v1/notices/{id}|List with q, category, department, course, semester, year, offset and limit or fetch a single approved notice.|
|POST /v1/ask|Question of 1–500 characters, optional scope fields and previous_id. Returns related or unavailable, claims, source objects, answer and lookup timestamp.|
|POST /v1/ask/stream|Newline-delimited JSON. Events are searching, claim, done or error. Sends validated passages, never unverified model tokens.|

The service uses 404 for absent notices, 413 for missing or excessive request length, 422 for invalid fields, 429 for rate limits and 503 for service failures. An evidence gap returns 200 with an unavailable status.

## Project guide

- [Operations, collection, backups and release](docs/OPERATIONS.md)
- [Evaluation results and limitations](docs/EVALUATION.md) · [Raw measurements](eval/results.json)
- [Phase 0 lab](PHASE0.md) · [GGSIPU analysis](PHASE1.md) · [Build lessons and troubleshooting](docs/LESSONS.md)
- [Portfolio, demo script and interview guide](docs/PORTFOLIO.md) · [Mobile screenshot](docs/offline.png)
- [Original roadmap and cost estimates](ROADMAP.md) describes targets. The implementation and measured results above describe what runs today.

This is a locally tested pilot. Public rollout requires site policy and licensing review, held-out evaluation, tested access controls, resource isolation, monitoring and an institution-approved host. Review PyMuPDF's AGPL/commercial terms, model cards and [frontend notices](THIRD_PARTY.txt) before distribution.
