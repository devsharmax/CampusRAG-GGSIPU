# UniQuery-RAG · GGSIPU

UniQuery-RAG helps students at Guru Gobind Singh Indraprastha University (GGSIPU) find exam dates, deadlines and answers in official notices.<br>
It combines SQL lookups with keyword and semantic search, then links answers to the relevant PDF pages.<br>
**[Try UniQuery-RAG live](https://uniquery-rag.vercel.app/)** · [Hosting and updates](docs/HOSTING.md)

UniQuery-RAG is an independent student project. Check [GGSIPU](https://www.ipu.ac.in/) for revisions and read the [university disclaimer](https://www.ipu.ac.in/disclaimer.php) before relying on a schedule.

![UniQuery-RAG chat interface](docs/server.png)

## Search the last two months

Try **Show the past 30 notices**, **List all deadlines**, **Show all exam notices** or **When are the Ph.D. interviews?** Both builds return multiple source cards for these requests. For one paper, try **When is PES 901?** Select a source to check the upload date, issue date and cited PDF page.

The hosted site lists two calendar months of official PDF notices. Try **datesheet**, **B.Tech datesheet** or **Show all notices of past 2 months**. The hourly worker removes expired files and text as described in [Hosting](docs/HOSTING.md). The [30-notice sample](docs/NOTICES.md) is retained for reproducible tests and the offline file.

The server checks for new notices hourly. Some PDFs have only a few searchable pages. Check the linked original for missing details and confirm dates before making plans.

## Choose how to run it

|Mode|Start|Capabilities|
|---|---|---|
|Standalone|Open the downloaded **UniQuery-RAG.html** in a browser|Embedded snapshot, local BM25 keyword search, saved notices and category filters. Internet needed for original PDFs.|
|Docker|Run the setup commands below|React, FastAPI, PostgreSQL, verified neural models, exact cosine + BM25 fusion, streaming, review CLI and hourly worker.|
|Local Python|Follow [development setup](#development-setup)|SQLite by default, optional PostgreSQL, Chroma, Qdrant and constrained LLM.|

### Docker quick start

Use Python 3.12, Git and Docker Compose v2. Run the commands from the checkout. First startup needs internet access for images, dependencies and roughly 45 MB of retrieval models and 469 MiB of generator weights. No paid API is required.

```bash
git clone https://github.com/devsharmax/UniQuery-RAG.git UniQuery-RAG
cd UniQuery-RAG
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

### Conversation across university notices

The hosted assistant adapts the conversation, hybrid ranking and numbered context from [Multimodal-RAG-Assistant](https://github.com/devsharmax/Multimodal-RAG-Assistant). Try “When is the USBAS PhD interview?”, then “What documents should I bring?”, then switch to “When is Diwali?” or “Summarize admissions updates”.

- The client supplies at most six recent source IDs. The service resolves them against active notices and current filters. A new subject can start a fresh search.
- The hosted service combines keyword and semantic rankings with weighted reciprocal rank fusion. If general retrieval fails, the configured model can suggest a search phrase. The original constraints stay in the query. Programme and paper lookups retain their structured routes.
- A topic overview selects up to five source passages. Each proposed summary is checked against its own source. Click the inline page references to read the evidence. Low-confidence model output falls back to excerpts.
- New PDFs can contribute native text, labelled table rows, scanned pages and text in large embedded images. The worker processes at most four embedded image regions per PDF. It skips low-confidence figure text and numeric figures. It does not infer values from plots. Existing approved notices are unchanged.
- Schedules distinguish partial row coverage from a full PDF. Always check the original and subsequent revisions.

**Answers.** Docker runs Qwen2.5 0.5B Instruct through a local llama.cpp API. It receives the question and passages from the matching document. The server checks the response against those passages and attaches citations from the database. Unsupported output or a model timeout triggers an extractive fallback. Source lists and date ranges use deterministic rules. Explicit overview requests may also use a model for short summaries. Generation checks are imperfect, so verify the cited page. See [operations](docs/OPERATIONS.md) for configuration.

**Updates.** The hosted collector checks four university listings every hour and processes up to 16 attachments per run. Official links appear before their text is approved. See [hosting](docs/HOSTING.md) for retention and [operations](docs/OPERATIONS.md) for local Docker settings.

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
# Optional six additional public timetable probes
python -m eval.run --live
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

## Timetable extraction and multimodal tools

The scheduled collector deskews ruled landscape scans and reads the grid using Tesseract. For up to three difficult pages per PDF it can retry with RapidOCR on CPU. The parser checks the session headers, semester, date, weekday, paper code, branch and batch. It supports odd and even four-column semester grids with the specified morning and afternoon slots. Other layouts can remain pending. A successful row does not certify the entire page.

Digital notices use PyMuPDF. Complete table rows retain their column names. Exam schedules require structured fields. Each searchable chunk keeps document and page context. Single years, short and long ranges, explicit year lists and reappear markers are supported. The collector retries eligible older pending datesheets in small batches without replacing reviewed records. Conflicts and revised notices still require review. The two-month retention window applies to the original notice.

Try “when is social media analytics exam usar”, “SMA exam USAR”, or “social media analytcis exam kab hai”. The lookup can repair one long word in a unique multiword subject. Codes, dates and batch years are never fuzzy matched.

### Reproduce the measurements

Install Tesseract with English data, then run these commands from the repository root in the project environment.

```sh
python -m pip install -r requirements.txt -r requirements-ocr.txt
python -m eval.tables --rapid
python -m campus.models
python -m eval.bge --baseline
```

Set `CAMPUS_RAPID_OCR=1` for local ingestion. Use `python -m eval.tables --usar-page page11.png` with the rendered [USAR timetable page](https://www.ipu.ac.in/Pubinfo2027/nt201126170724_c7bb0092c2671d2b.pdf#page=11). The target is one reviewed ARD403 row, not a measure of whole-document accuracy.

The manual [CPU workflow](.github/workflows/benchmark.yml) installs the optional BGE dependencies. [This run](https://github.com/devsharmax/UniQuery-RAG/actions/runs/52679669107) compared the first retrieved document and page with 46 answerable fixed references. It excluded model download time and measured search through reranking of the top ten candidates. These are retrieval scores, not live chatbot answer accuracy.

| CPU pair | Dense top 1 | Reranked top 1 | Median search |
|---|---:|---:|---:|
| MiniLM | 36/46 | 40/46 | 84 ms |
| BGE small and BGE reranker base | 36/46 | 43/46 | 776 ms |

### Local vision tools

Only use trusted local PDFs. The following optional commands run outside the public API and never publish model guesses.

- `python -m campus.visual notice.pdf --review-page 11` tries the extractor first. If there are no scan rows, it asks a local Ollama server with `qwen2.5vl:7b` installed for review candidates. Compare each field against the page before approval.
- `python -m campus.visual notice.pdf --clip-query "exam timetable"` ranks up to five pages by visual similarity. This experiment requires PyTorch, Transformers 4.x and a locally cached `openai/clip-vit-base-patch32` model with safetensors. Scores identify pages only. Public CLIP search remains future work.

## Future scope

Future work includes questions with several simultaneous spelling errors or incomplete sentences. For example, UniQuery-RAG could interpret “meri ecomerce ki exm kb h?” as “When is my E-Commerce exam?”

- **Conditional query rewriting.** Keep direct SQL lookups for clear questions. Expand the existing fallback to handle more multilingual follow-ups while preserving paper codes, dates, semesters and batch years.
- **Fallback search.** If an exact lookup fails, run BM25 keyword search and vector search in parallel. Use the combined results to identify likely subjects, then check the matching SQL records and applicable revisions before giving a date or time.
- **Clarification.** If several papers still match, ask for the programme or paper code. Never silently change one code into another.
- **Robustness evaluation.** Test 200 additional questions covering spelling, grammar, abbreviations, Hinglish, incorrect paper codes and incomplete requests. Compare answer accuracy, safe abstention, response time and API usage against the current system.

## Project guide

- [Operations, collection, backups and release](docs/OPERATIONS.md)
- [Interactive checks](eval/report.html) · [Evaluation results and limitations](docs/EVALUATION.md) · [Raw measurements](eval/results.json)
- [Phase 0 lab](PHASE0.md) · [GGSIPU analysis](PHASE1.md) · [Build lessons and troubleshooting](docs/LESSONS.md)
- [Portfolio, demo script and interview guide](docs/PORTFOLIO.md) · [Mobile screenshot](docs/offline.png)
- [Original roadmap and cost estimates](ROADMAP.md) describes targets. The implementation and measured results above describe what runs today.

This is a locally tested pilot. Public rollout requires site policy and licensing review, held-out evaluation, tested access controls, resource isolation, monitoring and an institution-approved host. Review PyMuPDF's AGPL/commercial terms, model cards and [frontend notices](THIRD_PARTY.txt) before distribution.
