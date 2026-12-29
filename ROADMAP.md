# UniQuery-RAG | Engineering roadmap

**First release** • A student can search one approved public notice collection, ask a question, inspect the supporting passage and follow its dated link. If the evidence is missing, stale or ambiguous, the system explains the gap. Never imply complete campus coverage.

**Planning assumptions** • One developer, 30 working days at 4–6 focused hours/day, basic Python familiarity, one accessible static listing, English first, up to 500 notices and 10,000 chunks. Budget another 1–2 weeks for a first programming project. A protected portal, heavy scanning, complex tables or multilingual requirements trigger re-estimation. Day 30 targets a controlled pilot. Production hardening may take another 4–8 weeks plus institutional review. The GGSIPU prototype and inspected listings are described in PHASE1.md. Prices and production targets remain estimates.

## Scope and release decisions

|Area|Pilot MVP|Production release|
|---|---|---|
|Sources|One policy-approved public listing, HTML and searchable PDFs, manual review queue|Multiple approved adapters, validated OCR and tables, removal reconciliation, ownership and incident procedures|
|Freshness|Scheduled conditional fetches, revision history, manual withdrawal and supersession review|Monitored refresh objective, automatic alerts, reviewed conflict resolution, tested rollback|
|Answers|Single-turn English, extractive fallback, optional constrained LLM, claim-level evidence|Validated follow-ups, bilingual and temporal tests, reviewed schedule extraction, personalized filters with consent|
|Search|Keyword baseline, exact cosine baseline, hybrid experiment|Best measured configuration, indexed search if needed, calibrated reranking and filters|
|UI|Responsive chat, search, latest list, date and department filters, linked excerpts|Accessible streaming after validation, PDF preview, history controls, themes, semester/course filters|
|Operations|Local Compose, private pilot, CI, backups, basic metrics|TLS, restricted admin roles, secrets rotation, load and restore tests, monitoring, on-call runbook|

## Technology decisions before implementation

|Layer|Start with|Reason and switch condition|
|---|---|---|
|Collection|Python 3.12, HTTPX, Beautiful Soup, APScheduler in a single worker|Cheap deterministic requests, easy fixture tests. Use Scrapy for large crawl queues. Try Playwright only for permitted JS-only content after checking public feeds.|
|Parsing|Beautiful Soup and PyMuPDF pending license review, Tesseract for flagged scans|Native text is faster and preserves coordinates. Check PyMuPDF AGPL/commercial obligations before distribution or hosted use. Consider pypdf for simple text. Compare PaddleOCR on reviewed hard scans before adding its runtime.|
|Models|Sentence Transformers with BGE-small-en-v1.5 for English|384 dimensions and practical CPU inference. Compare multilingual-e5-small on paired Hindi/English questions using its query and passage prefixes. Pin revisions, inspect licenses and rebuild the index on model changes.|
|Storage|PostgreSQL for authoritative metadata and chunks, local volume for originals, NumPy exact search then persistent Chroma for the vector lab|Exact search supplies a correctness reference. Use a single index owner or private Chroma server. Consider pgvector to reduce services. Move to Qdrant only if measured filter latency, concurrency or recovery needs justify it.|
|Retrieval|rank-bm25 plus dense search, reciprocal rank fusion, optional cross-encoder|Codes and dates benefit from literal matching. Dense search handles paraphrases. Reranking adds a model pass per candidate. Retain only measured gains.|
|Generation|Extractive evidence first, optional Ollama local instruct model or one approved Gemini/OpenAI endpoint|Local inference protects data but can be slow on CPU. Hosted inference trades usage charges and data review for simpler operations. Keep a small typed Python interface. Add LangChain when provider composition saves more code than it hides.|
|Service|FastAPI, Pydantic, SQLAlchemy, Alembic, React with Vite and Tailwind|Typed validation and OpenAPI, versioned migrations, simple client deployment. Next.js adds value for server-rendered public pages. Defer Redis until shared limits or repeated queries justify invalidation complexity.|
|Quality and delivery|pytest, Playwright browser tests, custom metrics, Docker Compose and GitHub Actions|Deterministic evidence checks first. Calibrate optional RAGAS judgments against humans. Use managed services when uptime warrants their cost.|

## System design

Solid paths show the intended system. Optional components are labeled. During the pilot, batch publication serializes index changes. Only the backend can read private stores.

```mermaid
flowchart LR
  W[Approved official pages] --> F[Scheduled fetch worker]
  F --> B[(Versioned originals)]
  B --> P[HTML / PDF / optional OCR]
  P --> Q[Quality and revision checks]
  Q -->|uncertain| H[Human review]
  H --> Q
  Q -->|accepted| D[(PostgreSQL)]
  D --> C[Chunk and embed worker]
  C --> V[(Chroma or Qdrant)]
  C --> K[BM25 snapshot]
  U[Student] --> R[React] --> A[FastAPI]
  A --> T[Normalize query and filters]
  T --> V
  T --> K
  V --> M[Fusion and optional reranking]
  K --> M
  M --> E[Recheck revisions and dates in SQL]
  D --> E
  E --> G[Extract or constrained LLM]
  G --> J[Claim and citation checks]
  J -->|answer or abstention| A
  A --> R
  A --> O[Metrics and redacted logs]
  F --> O
```

### Write path

1. Record run ID, scope and fetch time. Check site terms, robots rules, rate limits and allowed hosts including redirects. Fetch with timeouts, size caps, conditional headers and bounded backoff. Keep canonical listing and attachment URLs separately.
2. Hash bytes for file identity and normalized text plus material metadata for revisions. Identical content can share storage while retaining each publication's provenance. Parse isolated files with page and resource limits. Preserve headings, table headers and row associations. Quarantine missing dates, unreadable pages and uncertain links.
3. Stage immutable revisions and deterministic chunk IDs. Build both search snapshots, verify counts and sample reads, then change the active generation pointer in a SQL transaction. Retry failed jobs idempotently. Keep the previous generation for rollback. A failed crawl never implies deletion.
4. Recheck disappearances after complete runs. Suppress suspect records pending review. An explicit withdrawal blocks serving immediately. Newer publication alone does not establish supersession. Preserve the relationship and reason for every decision.

### Read path

```mermaid
sequenceDiagram
  participant S as Student
  participant A as API
  participant I as Search
  participant D as Evidence store
  participant G as Answer builder
  S->>A: Question and optional filters
  A->>I: Active generation, query, applicable scope
  I-->>A: Ranked chunk IDs
  A->>D: Resolve current status, passages and provenance
  D-->>A: Eligible evidence and possible conflicts
  alt Missing, stale or incompatible evidence
    A-->>S: Clarification or unavailable with reason
  else Sufficient evidence
    A->>G: Numbered untrusted passages
    G-->>A: Claims with passage IDs
    A->>D: Recheck status and map citations
    A-->>S: Validated claims or quoted evidence
  end
```

Use the confirmed university timezone for relative dates. Store publication, event, deadline and observation times separately. Preserve date-only precision. Ask for missing cohort details when they change the answer. Show conflicting dated excerpts together without selecting a winner. For current deadlines, suppress definitive answers after a missed freshness threshold. Historical queries must label archived material. Never infer publication from upload time.

Generate URLs, dates, page numbers and quotations from storage. Require a verified official source and publication date for each factual claim. Linking a passage proves provenance only. Check that it actually entails the claim, including exceptions, audience, numbers and negations. Start with verbatim passages and deterministic templates for deadlines. Fail closed on validation errors. Never stream unchecked model tokens. Treat document instructions as inert data and give the generator no tools or credentials.

### Logical schema and API contracts

|Relation|Key fields and constraints|
|---|---|
|sources|id, listing_url unique, allowed_hosts, timezone, policy_reviewed_at, last_success|
|runs|id, source_id FK, started_at, finished_at, complete, counts, error_code|
|notices|id, source_id FK, canonical_url, source_key, status, current_revision_id, unique(source_id, source_key)|
|revisions|id, notice_id FK, run_id FK, title, published_on, date_evidence, fetched_at, content_hash, category, department, course, semester, academic_year, unique(notice_id, content_hash)|
|documents|id, revision_id FK, official_url, blob_key, sha256, mime, parser_version, quality_status|
|events / relations|event revision, kind, local date/time, zone, evidence span / from_revision, to_revision, relation, reviewer|
|chunks|id, document_id FK, ordinal, page, section, offsets, text, chunker_version, unique(document_id, chunker_version, ordinal)|
|generations / memberships|generation ID, model revision, dimension, state, created_at / unique(generation_id, chunk_id), vector key|

Index status, publication date and common scope filters. Keep anonymous chat stateless initially. Add expiring, owner-scoped sessions only with an approved retention policy.

- POST /v1/ask accepts question (1–1000 characters), optional scope filters and as-of date. Returns status (answered, clarify, conflict, unavailable), claims with citation IDs, citations with title, official URL, publication date, page or section and quote, checked_at and request_id.
- GET /v1/notices supports search, filters and cursor pagination. GET /v1/notices/{id} returns metadata and permitted excerpts. GET /health/live and /health/ready distinguish process health from usable data. Keep /docs private in production.
- Use 422 for invalid input, 429 with retry guidance for throttling, 503 for unavailable infrastructure. An evidence gap is a successful request with an unavailable status. Run ingestion as a private command. Never accept arbitrary crawl URLs from students.

## Planned repository

See README.md for the working prototype. Paths below describe the planned production layout.

```text
UniQuery-RAG/
  ROADMAP.md
  PHASE0.md
  labs/phase0.py
  pyproject.toml
  uv.lock
  .env.example
  .gitignore
  config/sources.yaml
  src/campusrag/
    settings.py
    ingest/{fetch,adapters,parse,ocr,revisions,worker}.py
    storage/{models,session,blobs,generations}.py
    retrieval/{chunk,embed,dense,lexical,fusion,rerank}.py
    answers/{scope,temporal,evidence,generate,validate}.py
    api/{main,schemas,routes,limits}.py
    telemetry.py
  migrations/versions/
  web/src/{App.tsx,api.ts,components/,styles.css}
  tests/{fixtures,unit,integration,api,e2e}/
  eval/{cases.jsonl,run.py,metrics.py,reports/}
  infra/{Dockerfile.api,Dockerfile.web,compose.yaml,backup.sh,restore.sh}
  .github/workflows/ci.yml
  docs/{decisions,runbooks,portfolio}/
```

## Phase dependencies, effort and commit milestones

Each row ends in a proposed Git commit subject and a review gate. Hours are pilot effort including learning. The [engineering lab](docs/LESSONS.md) maps the phases to working code and experiments. See the [evaluation report](docs/EVALUATION.md) for measured results and remaining release gates.

|Phase|Depends on and knowledge|Hours|Commit milestone and acceptance test|
|---|---|---:|---|
|0 Fundamentals|Basic Python and terminal|6|Add retrieval lab · explain cosine, ranking, abstention and RAG vs tuning, pass lab tests|
|1 Design|0, HTTP and SQL|8|Define source and answer contracts · approve domain, timezone, scope and 10 user stories including failure cases|
|2 Collection|1, HTML and HTTP|16|Add approved listing adapter · compare 30 entries manually or all if fewer, capture every in-scope link, zero duplicate revisions on replay|
|3 Processing|2, Unicode and files|14|Add versioned extraction · check 20 documents or all available, preserve every sampled date and row or quarantine it|
|4 Embeddings|3, vector arithmetic|10|Add reproducible chunk experiments · compare two sizes and overlaps, record recall and index size|
|5 Index|4, metadata and SQL|8|Add persistent index · restart, filter, replace and delete tests pass, compare ANN with exact top 5|
|6 RAG|5, ranking and prompts|18|Add cited answer pipeline · compare dense, lexical, fusion and reranked retrieval on development set, reject unknown IDs|
|7 Applicability|6, date handling|10|Add scope and status rules · pass 12 boundary, conflict, expiry and withdrawal tests|
|8 Backend|7, REST and validation|12|Expose typed API · contract, limits, failure and redacted logging tests pass|
|9 Frontend|8, React state|14|Build student search and chat · pass keyboard and mobile flows including unavailable state and opening evidence|
|10 Updates|2–9, jobs and transactions|8|Schedule safe refresh · simulate change, outage, removal and restart without partial publication|
|11 Evaluation|1–10, statistics|12|Publish held-out comparison · report metrics, errors and release decision using frozen corpus|
|12 Security|8–11, threat modeling|6|Test pilot defenses · reject malicious fixtures and run concurrency test without leaking secrets|
|13 Delivery|10–12, containers|8|Ship private pilot · clean Compose startup, CI and isolated restore drill pass|
|14 Extensions|11–13, error analysis|2|Record extension decision · require measured failure and proposed experiment or defer|
|15 Portfolio|11–14, technical writing|6|Document reproducible demo · second reader can run it and trace a claim to evidence|

## 30 working days

|Day|Phase|Work and observable result|
|---:|---:|---|
|1|0|Run the lab, calculate one score by hand and explain the failure case.|
|2|0–1|Review HTTP, SQL and Git. Identify official owner, access policy and scope.|
|3|1|Draw contracts, define freshness target and collect candidate questions before retrieval tuning.|
|4|2|Inspect official listing, pagination, relative links and public feeds. Save permitted fixtures.|
|5|2|Implement bounded HTTP client and test redirects, retries, robots and rate limits.|
|6|2|Parse listings and attachments. Check against manual inventory and replay twice.|
|7|3|Store revisions, normalize HTML and retain structured headings and source spans.|
|8|3|Extract PDF pages and tables. Detect scans and test OCR or quarantine path.|
|9|3|Review extraction sample, fix date errors, label relevant passages and reserve test notices.|
|10|4|Compare fixed and heading-aware recursive splitting at 200 and 400 tokens, with 0 and 40 overlap.|
|11|4|Batch embed within model token limits, compare exact cosine results and record model revision.|
|12|5|Persist Chroma collection, verify metadata filtering and restart.|
|13|5–6|Test replacement and deletion. Implement dense and BM25 baselines.|
|14|6|Fuse rankings, deduplicate evidence and compare cross-encoder on top 10 candidates.|
|15|6|Build quote-first answers, citation resolver and refusal cases.|
|16|6–7|Test optional constrained generation against quotes. Add audience and date filters.|
|17|7|Test supersession, conflicting notices, tomorrow and next-week boundaries in local time.|
|18|8|Implement typed FastAPI endpoints and SQL integration tests.|
|19|8|Exercise error contracts, rate limits, readiness and request tracing.|
|20|9|Build responsive latest list, search, filters and source cards.|
|21|9|Connect chat, loading, error and empty states. Verify keyboard navigation.|
|22|9–10|Run mobile and desktop end-to-end tests. Wire scheduled worker.|
|23|10|Simulate changed attachments, incomplete crawl, duplicate jobs and rollback.|
|24|11|Freeze corpus, labels and configurations. Independently review held-out answers.|
|25|11|Run paired comparisons, inspect failures and record a go/no-go decision.|
|26|12|Test injection, unsafe links, parser limits, privacy and load.|
|27|13|Build containers, run CI and start a clean private staging instance.|
|28|13|Restore backup, test alerts and rehearse rollback. Use remaining time for blockers.|
|29|14–15|Review failure counts, defer unsupported extensions, capture screenshots and benchmark report.|
|30|15|Rehearse demo, publish local README and interview notes, review release checklist.|

If a gate fails, spend the next session repairing it. Cut optional generation, reranking, OCR automation and styling before reducing evidence checks. Security and tests begin with the first component. Days 25–28 are verification checkpoints.

## Evaluation protocol

Aim for 100 manually reviewed questions based on actual approved sources, split 40 development and 60 held out by notice family including revisions. Reserve 40 answerable and 20 unavailable, ambiguous or conflicting cases in the test set. Include codes, paraphrases, schedule rows, exceptions, withdrawn notices and relative dates. Record case ID, question, audience, as-of timestamp, expected disposition, acceptable answer, relevant revision IDs, supporting spans, official URLs, publication dates and reviewer. Have a second reviewer resolve ambiguous labels. If the corpus is small, report counts and uncertainty and avoid broad quality claims.

Use the same snapshot, filters, generator and context budget. Compare exact dense, BM25, hybrid and hybrid with reranking. Fuse with score(d) = sum over lists containing d of 1/(60 + one-based rank of d). Ranks avoid mixing incomparable raw score scales. Try semantic boundaries or parent context only if missed evidence crosses chunks. HNSW traverses sparse upper graph layers then explores neighbors on denser layers. Higher search breadth usually improves recall at greater latency. For migration, backfill a versioned Qdrant collection with matching dimension, distance and payload filters, shadow queries against exact search, reconcile changes, switch the read pointer and retain rollback.

|Measure|How to compute or review|
|---|---|
|Precision@5, Recall@5|Unique relevant revisions in first five divided by five and by total relevant revisions respectively. Average on answerable cases.|
|MRR, NDCG@5|Mean reciprocal first relevant rank, zero on miss. Divide sum of binary relevance/log2(rank+1) through five by ideal ordering's sum.|
|Context precision and recall|Useful supplied passages / supplied passages, covered gold evidence units / required units.|
|Answer relevance and faithfulness|Human rubric for directly answering the question and fraction of factual claims entailed by the cited text. Track abstentions separately.|
|Citation and temporal accuracy|Correct claim-to-source links including dates and page / links checked. Correct time-sensitive dispositions / temporal cases.|
|Hallucination rate|Replies with any unsupported factual statement / factual replies. Report raw counts and mark empty denominators undefined.|
|Latency and cost|Warm and cold p50/p95, retrieval and generation timings, token counts and billed cost per request. Record hardware and concurrency.|

**Proposed pilot gates** • Recall@5 ≥ 90%, MRR ≥ 0.80, ≥ 85% of answerable cases correctly answered, all 20 negative or ambiguous cases handled safely, zero unsupported claims, all dates and links checked, zero withdrawn sources served as current. Target warm p95 ≤ 3 s for extractive answers at five concurrent users across 200 requests, under 1% server errors. Test hosted generation separately. Record paired differences and confidence intervals before adopting slower components. Passing a finite test cannot guarantee future correctness.

## Operations and budget

Illustrative USD estimates per month, excluding labor, tax and existing hardware. Confirm vendor prices, region, data residency and retention before purchase.

|Scenario|Assumptions|Budget|
|---|---|---:|
|Local learning|Existing CPU, local storage, open models, no hosted API|$0 incremental service fees plus power|
|Private pilot|One 4–8 GB CPU VM $15–40, backups and storage $2–10, static hosting $0–5|$17–55 plus generation|
|Small managed deployment|App and worker $40–120, PostgreSQL $25–100, vector service $0–80, storage, monitoring and backups $10–50|$75–350 plus generation and any redundancy|
|Hosted generation example|10,000 calls × 1,500 input and 250 output tokens at assumed $0.50 and $2 per million respectively|$12.50 total, $0.00125 per call|

Multiply actual input and output token totals by their respective rates per million and divide by one million. Include retries, rewriting, evaluation calls and hosted embeddings separately. Local GPU rentals are excluded. Raw float32 storage for 10,000 × 384 dimensions is 15.36 MB before graph, text and database overhead. Free static hosting can serve React. Sleeping API instances, ephemeral disks, job quotas and weak CPU make free tiers unreliable for continuous ingestion. Never store the only index or originals on ephemeral disk.

Production checklist: outbound host allowlist and private-network blocking, sandbox parsers, escape rendered content, TLS, least-privilege DB roles, secrets outside Git, no raw student queries in default logs, retention review, request limits and dependency scanning. Cache only by generation, scope, date and query with immediate withdrawal invalidation. Alert on refresh lag, parser failures, empty indexes, citation failures, latency and spend. Back up SQL and originals daily with encryption, restore into isolation and rebuild indexes. Agree recovery objectives with the university before launch.

## Reading sequence

- Days 1–3 • [Python tutorial](https://docs.python.org/3/tutorial/), [Git book](https://git-scm.com/book/en/v2), [PostgreSQL tutorial](https://www.postgresql.org/docs/current/tutorial.html), [original RAG paper](https://arxiv.org/abs/2005.11401).
- Days 4–9 • [Robots standard](https://www.rfc-editor.org/rfc/rfc9309), [Beautiful Soup](https://beautiful-soup-4.readthedocs.io/en/latest/), [PyMuPDF](https://pymupdf.readthedocs.io/en/latest/).
- Days 10–17 • [Sentence Transformers retrieval](https://www.sbert.net/examples/sentence_transformer/applications/semantic-search/README.html), [Chroma](https://docs.trychroma.com/), [Qdrant](https://qdrant.tech/documentation/), [HNSW paper](https://arxiv.org/abs/1603.09320).
- Days 18–30 • [FastAPI](https://fastapi.tiangolo.com/tutorial/), [React](https://react.dev/learn), [RAGAS](https://docs.ragas.io/), [OWASP LLM risks](https://genai.owasp.org/), [Docker Compose](https://docs.docker.com/compose/), [GitHub Actions](https://docs.github.com/en/actions).

Portfolio evidence should include a successful lookup, an abstention, a revision replay and a measured trade-off. Use only observed numbers in résumé bullets. A useful interview narrative follows one question from ingestion through ranking, validation and a failure that changed the design.
