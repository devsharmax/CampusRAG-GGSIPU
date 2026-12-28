# CampusRAG hosting

[Open the public site](https://campusrag-ggsipu.vercel.app/) · [Check the current catalog](https://campusrag-ggsipu.vercel.app/health/ready) · [View collector runs](https://github.com/devsharmax/CampusRAG-GGSIPU/actions/workflows/notices.yml)

## Production

Vercel Hobby serves the React client and FastAPI in Mumbai. The hosted search uses BM25 and document filters. Docker remains available for hybrid search with MiniLM and the local generator. Supabase holds a private PostgreSQL schema and private PDF bucket. The public read function uses the university upload date in India and includes every eligible PDF listing less than two calendar months old. Approved pages include searchable excerpts. Unprocessed and pending documents expose only the original listing metadata and link. Visitors follow source links to official university PDFs.

The Vercel function needs SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in Production. Set GROQ_API_KEY in Vercel and redeploy to enable generated answers. The current default is GPT-OSS 20B via Groq. Optionally set GROQ_MODEL to an available free model supported by the Groq account. Questions and matching excerpts may go to Groq. Never enter personal details. Without a key, or if validation or quota checks fail, the API returns source excerpts. Check usage.engine on a single-document question to verify generation. Listing requests use deterministic logic.

## Hourly collection

The workflow .github/workflows/notices.yml runs at minute 17 UTC each hour and supports manual dispatch on main. GitHub may delay or disable scheduled jobs on inactive public repositories. Check the collection timestamp and errors in readiness. PDF OCR runs on the GitHub runner. Changed PDFs are stored by digest and reviewed or automatically indexed under the same rules as Docker. Existing snapshot links can work before their files have been rechecked and archived.

The Supabase function in infra/cloud/index.ts verifies GitHub OIDC signatures, issuer, expiry, audience, repository ID, workflow, branch and event. It only accepts that workflow on main. The function handles authentication itself because the issuer is GitHub. Keep write access to main restricted. The runner never receives a persistent service key. On a new project, apply infra/cloud/schema.sql, update the project URL, OIDC audience and repository identifiers in both the worker and function, deploy the function and initialize records through a trusted operator. Never publish the private snapshot in build logs.

## Retention and coverage

The hosted worker checks the four feeds, up to 40 listing pages per feed, stopping after an older page. Duplicate PDF URLs share one record. It processes up to 16 PDFs per run, retaining capacity for rechecks. Personal results and similar material are link-only. The board may show a PDF before text extraction finishes. Scans and tables can require review. Use the official PDF when a card has only a title. The datesheet search accepts “datesheet”, “exam timetable”, “B.Tech datesheet” and “डेटशीट”. The show-all button ignores study filters for one request.

The public window closes at midnight in Asia/Kolkata on the two-month anniversary of upload, clamped to the last valid day of the month. The next successful worker snapshot removes expired rows and revision text and deletes archived PDFs through Supabase Storage. A digest shared by active notices stays until the last copy expires. A failed cleanup is retried on the next sync. This policy covers the hosted application database and private bucket. It cannot remove upstream university publications, exports, source fixtures, provider backups or downloaded copies.

For a fresh deployment apply infra/cloud/schema.sql and deploy infra/cloud/index.ts together. The Supabase catalog's date check is independent of the collector. Check link_only_count and count at /health/ready. The standalone HTML is a fixed teaching snapshot.

## Redeployment

The production release was deployed directly. Changes to indexed notices become visible without a site rebuild. For application changes, rebuild the client with `cd web && npm ci && npm run build && cd ..`, then run `python tools/package_cloud.py` from a clean checkout. Deploy only runtime/vercel to the existing campusrag-ggsipu project with the Vercel CLI. Keep the project's production environment variables. Test /health/ready and /v1/ask/stream after release.

The repository root configuration is an alternative split deployment. The Render blueprint runs the Docker backend on the free plan with a Supabase session pooler DATABASE_URL and Groq LLM_API_KEY. For that option only, configure CAMPUS_API_ORIGIN with the Render HTTPS origin in the Vercel frontend build. Never place secrets in the client. Do not launch another collector against the same database.
