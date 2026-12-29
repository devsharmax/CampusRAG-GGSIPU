# CampusRAG hosting

[Open the public site](https://campusrag-ggsipu.vercel.app/) · [Check the current catalog](https://campusrag-ggsipu.vercel.app/health/ready) · [View collector runs](https://github.com/devsharmax/CampusRAG-GGSIPU/actions/workflows/notices.yml)

## Production

Vercel Hobby serves the React client and FastAPI in Mumbai. Hosted search combines BM25 with Supabase pgvector using reciprocal rank fusion. It enforces course, paper code and study filters. The API falls back to keyword search if embeddings are missing or the vector service times out. Docker remains available for hybrid search with MiniLM and the local generator. Supabase holds a private PostgreSQL schema and private PDF bucket. The public read function uses the university upload date in India and includes every eligible PDF listing less than two calendar months old. Approved pages include searchable excerpts. Unprocessed and pending documents expose only the original listing metadata and link. Visitors follow source links to official university PDFs.

The Vercel function needs SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in Production. Set GROQ_API_KEY in Vercel and redeploy to enable generated answers. The current default is GPT-OSS 20B via Groq. Optionally set GROQ_MODEL to an available free model supported by the Groq account. Questions and matching excerpts may go to Groq. Never enter personal details. Without a key, or if validation or quota checks fail, the API returns source excerpts. Check usage.engine on a single-document question to verify generation. Listing requests use deterministic logic.

## Hourly collection

The workflow .github/workflows/notices.yml runs at minute 17 UTC each hour and supports manual dispatch on main. GitHub may delay or disable scheduled jobs on inactive public repositories. Check the collection timestamp and errors in readiness. PDF OCR runs on the GitHub runner. Changed PDFs are stored by digest and reviewed or automatically indexed under the same rules as Docker. Existing snapshot links can work before their files have been rechecked and archived.

The Supabase function in infra/cloud/index.ts verifies GitHub OIDC signatures, issuer, expiry, audience, repository ID, workflow, branch and event. Only that workflow on main can update notices. An independent token allows the database scheduler to invoke expiry alone. The function handles authentication itself because the issuer is GitHub. Keep write access to main restricted. The runner never receives a persistent service key. On a new project, apply infra/cloud/schema.sql, update the project URL, OIDC audience and repository identifiers in both the worker and function, deploy the function and initialize records through a trusted operator. Never publish the private snapshot in build logs.

## Retention and coverage

The hosted worker checks the four feeds, up to 40 listing pages per feed, stopping after an older page. Duplicate PDF URLs share one record. It processes up to 16 PDFs per run, retaining capacity for rechecks. Personal results and similar material are link-only. The board may show a PDF before text extraction finishes. Scans and tables can require review. Use the official PDF when a card has only a title. The datesheet search accepts “datesheet”, “exam timetable”, “B.Tech datesheet” and “डेटशीट”. The show-all button ignores study filters for one request.

The public window closes at midnight in Asia/Kolkata on the two-month anniversary of upload, clamped to the last valid day of the month. Supabase checks at midnight IST and retries hourly. Both this job and each successful worker snapshot remove expired rows and revision text and delete archived PDFs through Supabase Storage. A digest shared by active notices stays until the last copy expires. A failed cleanup is retried on the next sync. This policy covers the hosted application database and private bucket. It cannot remove upstream university publications, exports, source fixtures, provider backups or downloaded copies.

For a fresh deployment apply infra/cloud/schema.sql and deploy infra/cloud/index.ts together. The Supabase catalog's date check is independent of the collector. Check link_only_count and count at /health/ready. The standalone HTML is a fixed teaching snapshot.

## Redeployment

The production release was deployed directly. Changes to indexed notices become visible without a site rebuild. For application changes, rebuild the client with `cd web && npm ci && npm run build && cd ..`, then run `python tools/package_cloud.py` from a clean checkout. Deploy only runtime/vercel to the existing campusrag-ggsipu project with the Vercel CLI. Keep the project's production environment variables. Test /health/ready and /v1/ask/stream after release.

The repository root configuration is an alternative split deployment. The Render blueprint runs the Docker backend on the free plan with a Supabase session pooler DATABASE_URL and Groq LLM_API_KEY. For that option only, configure CAMPUS_API_ORIGIN with the Render HTTPS origin in the Vercel frontend build. Never place secrets in the client. Do not launch another collector against the same database.


## Hosted search and maintenance

Apply infra/cloud/search.sql after schema.sql. Deploy semantic.ts as campus-semantic and index.ts as campus-sync. Both verify their own credentials. Set CAMPUS_SEARCH_TOKEN in Vercel to the private lookup token in campusrag.search_keys and redeploy. Never expose refresh or expiry credentials to the web application. Update the function URLs for your project before applying index_schedule.sql and expiry.sql. Supabase runs gte-small on up to 12 missing approved passages per minute. A revision invalidates previous vectors and removing a record deletes its vectors. The public API reports the configured backend in /health/ready and the number of semantic candidates in vector_hits on ranked answers.

Use the Update GGSIPU notices workflow with bulk set to general, sheets or all to process outstanding eligible listings in batches of 12. It skips previously reviewed files. Inspect the job reports for failed downloads and review the pending queue before publishing ambiguous pages. The scheduled run uses normal mode.

Try “Compare USLLS and USBAS PhD interview dates” for separate, source-checked answers across two schools. Comparisons support two or three named school abbreviations, with one model request per source. A paper query such as “When is PC303?” uses the matching structured row directly. Tables show only available rows. Review the official schedule and any later changes before relying on a date.

## Structured exam answers

Apply infra/cloud/exam_lookup.sql after schema.sql. The read-only function accepts up to 128 paper codes per request. It returns approved rows from the existing two-calendar-month window. The API compares the notice ID, PDF digest, passage position and row content with the catalog snapshot and stops on a mismatch. It also checks the snapshot again before returning the answer.

Edit data/aliases.yaml to add subject and programme spellings. Dates and paper codes come from the live records. For example, “When is my E-Commerce exam?” lists available matches across programmes, while “IT-713” selects one code. The API uses the structured route for known rows, without an LLM call. General questions still use the existing hybrid retrieval and Groq evidence checks.

A reviewed row with previous_date can replace an earlier row for the same course, department, academic year, branch, semester, batch, paper code and subject. Two conflicting sessions without such a link require clarification. A pending change naming the exact code triggers a warning. The system does not infer every possible revision from unstructured PDF text. The confidence labels describe evidence quality and are not statistical probabilities. OCR-derived rows need confirmation in the linked PDF.
