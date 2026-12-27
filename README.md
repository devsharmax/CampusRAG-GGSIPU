# CampusRAG · Guru Gobind Singh Indraprastha University

An independent notice search prototype for GGSIPU students. It searches 11 selected official PDFs uploaded from 9–24 December 2026. It cannot establish current status or complete coverage. Check the original PDF, subsequent revisions and the [relevant university office](https://www.ipu.ac.in/disclaimer.php) before acting.

![Desktop interface](docs/server.png)

## Open it

Extract the ZIP, then open **CampusRAG.html** in a current browser. All app code, search data and fonts are embedded. No login, model, API key or local server is needed. Internet access is needed to visit the university or open PDFs. The independent illustration is decorative.

Try “When are the revised USAR B.Tech exams?” Follow the second page link to compare the summary to the table. Next ask “What is the MBA counselling date?” The MPO counselling notice must not be used for an MBA question. Use Notice board to browse individual summaries via Source details.

The interface keeps up to 20 chats in memory until reload. Questions are independent. Bookmarks and theme use browser storage where available. If local file storage is disabled, settings last only for the session. Avoid entering personal data.

## Optional Python service

Use Python 3.12 in the extracted folder. The FastAPI service serves the same interface. Requests on HTTP use the API with a fallback to the bundled snapshot. Bind to loopback for private development.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m uvicorn api:app --host 127.0.0.1 --port 8317
```

On Windows PowerShell activate with `.venv\Scripts\Activate.ps1`. Open http://127.0.0.1:8317/ or http://127.0.0.1:8317/docs for Swagger. GET /v1/notices returns the snapshot. POST /v1/ask accepts the example below and returns a status of related or unavailable and up to two source records with page summaries. Invalid payloads return 422.

```json
{"question":"When is the USBAS interview?", "category":"Admissions"}
```

## Rebuild and verify

Use Node 22.12+ and Python 3.12. The optional environment variable PYTHON selects an interpreter for the builder. Run these commands in a second terminal with the Python environment active.

```bash
cd web
npm ci
npm test
npm run build
cd ..
python -m pip install playwright
python -m playwright install chromium
python tests/browser.py
```

The browser test expects the server running on port 8317. It also loads the standalone HTML in an offline mobile viewport and writes screenshots to docs/. Python and JS tests share 21 small regression cases, one expected top source or abstention per question. Passing those cases is not an estimate of general retrieval accuracy.

## How it works

- data/notices.json stores the actual titles, PDF URLs, issuing dates where legible, listing upload dates, source paths, file SHA-256 and reviewed page-level summaries. Summaries are paraphrases and may omit details. No personal candidate lists or PDF copies are bundled.
- data/search.json contains spelling variants, topic anchors and required terms. retrieval.py computes BM25 weights and filters candidates. The frontend uses the same weights embedded at build time. A match indicates related material, never proof of complete coverage.
- web/src/app.jsx renders the React interface. web/src/search.js provides local search. api.py provides an optional REST interface. The demo has no LLM, learned embeddings, automatic crawling, online refresh, authentication or production storage.
- Changing a record requires source review, updated search rules and tests, rebuilding the HTML and restarting the service. Original PDF links can change after snapshot creation. If a file changes, quarantine the summary until it is reviewed again.

Read [Phase 0](PHASE0.md), [GGSIPU Phase 1](PHASE1.md) and the [longer development plan](ROADMAP.md). The plan describes future capabilities. The snapshot is an early prototype for testing requirements.
