# CampusRAG engineering lab

Use [the fundamentals lab](../PHASE0.md), then [the source analysis](../PHASE1.md). The [30-day plan](../ROADMAP.md#phase-dependencies-effort-and-commit-milestones) gives prerequisites, hours, proposed commits and release gates for each phase. The gates describe what to check before widening access. The [evaluation report](EVALUATION.md) distinguishes completed tests from outstanding validation.

All paths start at the checkout root. Install the Python, model, Node and browser dependencies in [development setup](../README.md#development-setup). For a first pass, run the tests on the seed database. Use a separate scratch database for collection. Never experiment with withdrawals in a shared database.

## Phases 2 and 3 · From an HTML row to a reviewable page

```mermaid
flowchart TD
  A[Allowed listing and page] --> B[Resolve link and upload date]
  B --> C[Conditional fetch]
  C -->|304 or same digest| D[Record check]
  C -->|New bytes| E[Archive by SHA-256]
  E --> F[Native text and tables or OCR]
  F --> G[Pending review]
  G -->|Correct and approve| H[Publish revision]
  H -->|Withdraw or conflict| I[Hide from retrieval]
```

1. Read `parse` and `Client.fetch` in `campus/ingest.py`. Resolve relative links against the listing URL before checking host and path. Treat a date in the upload column as publication metadata. Extract the issue date from the actual notice during review. A timeout tells us nothing about withdrawal.
2. Run the parsing, robots and incremental fetch tests in `tests/test_pipeline.py`. Change a fixture to a relative PDF path or an off-domain link. Expect only a permitted URL to reach the download stage. A content digest identifies equal bytes even when two listings mention the file. A changed digest invalidates the previous review.
3. Read `campus/extract.py`. Examine the native text and table candidates before the OCR path. Text extraction can lose the association between column headings and data. Whitespace cleanup cannot recover it. Preserve page numbers. Remove repeated furniture during summary review and keep captions that determine scope.
4. Follow [the operator walkthrough](OPERATIONS.md#import-and-review) to inspect one pending file, compare its original and complete the draft. Check that the decision is tied to this revision and that a replay creates no duplicate public item. Keep unreadable scans pending. A failed OCR run warrants checking `tesseract --list-langs`, the archive and process limits.

All four source listings supplied plain HTML. A dynamic-only replacement would need a new reviewed adapter. Look first for a documented public feed. If permitted, use Playwright to wait for a known table and pass its rendered HTML through the same validation path. Stop on authentication walls. The current worker parses HTML listings and PDF attachments only.

## Phases 4 and 5 · Build a searchable representation

Run `python -m campus.models`, then `python -m eval.run`. Find `chunk_sweep` in `eval/results.json`. In `campus/vectors.py`, a window of L words with overlap O advances L − O words. For a nonempty N-word passage, the count is 1 + ceil(max(0, N − L)/(L − O)). At 120/18 the next window starts 102 words later. Smaller windows may split a paper code from its date.

- **Fixed windows** give predictable bounds. This pilot windows a reviewed passage, prefixes its label and retains the parent record for citation.
- **Recursive splitting** tries sections, paragraphs, sentences and finally word boundaries. It preserves ordinary prose better but can still break a table.
- **Semantic splitting** places breaks where neighboring sentence vectors differ substantially. It needs a validated threshold and extra model calls. Short timetables rarely supply enough sentences.
- **Parent and child retrieval** matches small text then returns its enclosing passage. This preserves qualifications without feeding the model the entire document.

A token encoder produces a vector hᵢ per token. With attention mask mᵢ, the pooled vector is Σmᵢhᵢ/Σmᵢ. Padding contributes zero. Projecting x onto the unit vector y/‖y‖ gives x·y/‖y‖. Dividing by ‖x‖ yields cosine similarity. After normalization, a matrix-vector product gives all similarities in one pass. The code clamps the norm to avoid division by zero.

The chosen English MiniLM encoder runs locally in quantized ONNX batches of 16. A multilingual encoder such as multilingual-e5-small could improve Hindi paraphrases. It requires its own query and passage prefixes, new embeddings and a separately labeled test set. The cross-encoder scores pairs jointly and cannot replace a reusable embedding matrix. Only MiniLM was measured as a dense encoder in this build.

Use `python -m pip install -r requirements-vectors.txt` and run `python -m unittest discover -s tests -p test_vectors.py -v`. Exact search scans N vectors of dimension d in O(Nd) time. HNSW connects nearby vectors in layers. Sparse upper layers guide a greedy search, then a wider search explores the bottom layer. Increasing search breadth usually improves recall and costs latency. With 48 chunks, exact search is simple to audit. The [migration instructions](OPERATIONS.md#retrieval-settings) cover Chroma and Qdrant. Compare IDs against exact search after restart and withdrawal. A stale collection usually means mismatched generation, model or database settings.

## Phases 6 and 7 · Rank, constrain and cite

Read `retrieval.py`, `campus/engine.py`, `campus/generate.py` and `data/search.json` alongside a single question about ARD305. Follow the paper code from the normalizer to the returned PDF fragment.

1. Normalize synonyms and recognized Hindi phrases. A short follow-up can reuse a prior approved notice ID. A new topic must stand on its own. Terms like “latest” cannot be verified from the snapshot.
2. Match programme and semester, then map calendar words to India time. Filter by actual event or deadline dates. The USAR file has two affected days, so date-to-passage mappings matter. Hindi कल is interpreted as tomorrow in this pilot. Its past-tense meaning needs disambiguation.
3. Score lexical matches. With term frequency f, document length L and average A, set K = 1.5 × (0.25 + 0.75L/A). Multiply 2.5f/(f+K) by ln(1 + (N−df+0.5)/(df+0.5)) and sum across query terms. The fraction tends to 2.5 as f grows. Repeating a word has diminishing benefit. A rare code has low document frequency df and a larger weight.
4. Combine ranks. Reciprocal rank fusion sums 1/(60 + rank) for each list containing a candidate. A candidate at ranks 2 and 3 receives about 0.0320. A single first place receives about 0.0164. The two scoring scales never need calibration. In reranked mode a second model jointly scores the top ten pairs.
5. Check eligibility and select evidence. An optional model gets a short list from the winning document and a strict JSON schema. Reject unknown indexes. Construct page links from verified metadata, preserve the best match and check the SQL generation again. If no eligible result survives, return unavailable.

Try the [API examples](../README.md#api-examples) and the MBA negative case. Run the temporal paper alignment, ranking and unsafe output tests. If the wrong date appears, inspect the selected page, the issue and upload fields, date_rows and the server timezone before changing the embedding model. Phrase matching is a limited bilingual interface. It does not translate the evidence.

## Phases 8 and 9 · Deliver the answer to a browser

```mermaid
sequenceDiagram
  participant UI as React
  participant API as FastAPI
  participant R as Retrieval service
  participant DB as SQL store
  UI->>API: Question, filters, prior ID
  API-->>UI: searching
  API->>R: Validated request
  R->>DB: Read approved generation
  R->>R: Rank passages and constrain selection
  R->>DB: Check generation again
  R-->>API: Claims with source IDs or unavailable
  API-->>UI: claim events followed by done
```

Run `python -m uvicorn api:app --port 8317 --no-access-log`. Read the schemas and route handlers in `api.py` beside /docs. Inspect the stream with curl -N. A network packet can contain half a JSON record or several records, so `web/src/client.js` handles newline boundaries. Keep errors distinct from empty search results.

Read `web/src/Campus.jsx` for filters, history, saved IDs and source preview. Compare `web/src/search.js` with the server. The standalone file embeds data and code at build time. Rebuild with `cd web && npm ci && npm test && npm run build` in a separate terminal. From the root run `python tests/browser.py` against the seed server. Verify mobile navigation, source links, bookmarks, no-match text and theme changes. If updated DB records are missing, check whether you opened the standalone file. A PDF may block embedding. Use the original source link.

## Phase 10 · Refresh without losing provenance

Read `campus/cli.py` and `campus/store.py`. The SQL records table represents current state. Revisions preserve historical decisions. Runs record ingestion outcomes. SQL is authoritative and vector collections are derived. Replaying a successful sync should leave the published generation stable. Use [schedule instructions](OPERATIONS.md#schedule) only when approved. If a listing breaks, inspect status, HTML and last successful run before assuming mass removal. Replay the fixture tests for duplicate titles, revision changes, 404 responses and withdrawals. A board badge supports in-session discovery. External notifications are disabled.

## Phases 11 to 13 · Test a release

1. Run the [benchmark and load lab](EVALUATION.md#reproduce-and-challenge-the-results). Separate retrieval failures, unsupported claims, stale facts and citation errors. Prefer a tested small change over adding a model to every request.
2. Review untrusted inputs at each boundary. Test invalid URLs, oversized requests, misleading model output and stale approvals using `tests/test_pipeline.py`. Check the per-process throttle with a low limit in an isolated server. A reverse proxy needs a separate shared limit across workers.
3. Start Compose using [the quick start](../README.md#docker-quick-start). Inspect `Dockerfile`, `compose.yaml`, `.github/workflows/ci.yml` and `infra/`. Confirm both services are healthy, perform the isolated restore drill and compare a page citation. If setup fails, check model checksums, disk space, health logs and DB identity. Never print the contents of .env in an issue.
4. For free local demos the standalone HTML works without a server. A static host cannot run the collector or database. Sleeping web services add cold starts and ephemeral filesystems lose archives. Public use needs durable storage, access controls, backups and a named operator. See [the release boundary](OPERATIONS.md#delivery-and-security-boundary).

## Phases 14 and 15 · Choose an extension and defend it

The concrete failure is a digit error in a scanned table. Compare manual review with layout-aware OCR on blinded rows. Measure exact code, date, slot and audience agreement together. Only automate publication if an approved safety threshold and independent review justify it. An agent with browsing privileges would expand the trust boundary without fixing misread columns.

Consider calendar export only after testing rescheduling and cancellation against stable event IDs. Test adaptive reranking on ambiguous, unseen questions before adding branching logic. Graph retrieval needs evidence of missed multi-notice relationships. Voice, profiles, push alerts and a web admin surface introduce consent, identity and security work. The existing filters, saved notices, CLI and health routes cover the demo. Finish by following [the portfolio script](PORTFOLIO.md) and tracing one answer through code, source page and metric.
