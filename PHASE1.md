# Phase 1 · GGSIPU requirements and design review

**Goal** • Decide which public records can safely support a student question. Allow eight hours following the Phase 0 lab. Start with HTML links, HTTP status codes, date formats and SQL foreign keys. See README for installation and test commands.

## Source register

The [GGSIPU homepage](https://www.ipu.ac.in/) links to the following public listings. All four returned HTML tables during inspection. Rows held a linked title and an “Uploading Date” formatted DD-MM-YYYY. The examinations date sheet page exposed a Next link using page and limit parameters. Follow observed links within a bounded allowlist. Never guess future admissions paths.

|Listing|Prototype use|Failure to guard against|
|---|---|---|
|[Notices and circulars](https://www.ipu.ac.in/notices.php)|Facilities, holidays, events|Mixed student, personnel and recruitment content|
|[Exam notices](https://www.ipu.ac.in/exam_notices.php)|Internal marks and entry instructions|Student identifiers in titles and duplicate attachments|
|[Exam date sheets](https://www.ipu.ac.in/exam_datesheet.php)|Revised USAR and B.Arch schedules, final BDS theory schedule|Proposed and final schedules coexist. Table alignment matters.|
|[Admissions 2026](https://www.ipu.ac.in/adm2026/adm2026notices.php)|USBAS interviews, MPO counselling, NET validity|Session-specific pages, revisions and candidate lists|

At inspection, robots.txt returned HTTP 404. That observation grants no permission. Before enabling any recurring collection, recheck policy and robots, confirm university expectations, and exclude authentication, results portals, personal records and payments. Public access and permission to republish are separate questions. The university [disclaimer](https://www.ipu.ac.in/disclaimer.php) advises confirmation with the relevant office.

## Evidence and design decisions

1. The [USAR revision](https://www.ipu.ac.in/Pubinfo2027/nt091226113849_7de0cdcfcc67e5e9.pdf) is dated 8 December 2026 and listed on 9 December. The directory name contains 2027. None of those fields alone is an exam date. Keep document issue, web upload, scheduled event, and time of observation separate. Use Asia/Kolkata for university-local times.
2. The same USAR PDF appears under two listings. Keep both references and deduplicate the bytes. Its table places original and replacement dates side by side. Store the pair alongside cohort, code, batch, shift and page. A flat OCR text stream mixed columns during inspection. Verify the row visually before publishing.
3. The [revised USBAS notice](https://www.ipu.ac.in/Pubinfo2027/nt241226175350_f354352efab3c64e.pdf) has a different issue date and upload date. Only the revised document is included here. Use the supersedes field at approval and flag unresolved overlaps for review. An upload timestamp cannot resolve a conflict.
4. Static HTML supports a low-cost HTTPX and Beautiful Soup adapter. For future crawling, test one page at a time, revalidate hosts on redirects, limit bytes and concurrency, and keep retries bounded. Use Playwright only for a demonstrated need. Separate scanned PDFs for OCR plus human table review.

## Original prototype flow

The standalone build still uses this approach. See [the current server architecture](README.md#how-the-server-works) for the hybrid pipeline.

```mermaid
flowchart LR
  L[Four public listings] --> R[Review PDF pages]
  R --> D[11 records with dates and pages]
  D --> B[Python BM25 build]
  B --> H[Standalone React HTML]
  B --> A[Optional FastAPI]
  Q[Question] --> S[Topic and scope filters]
  S --> H
  S --> A
  H --> E[Related summaries or no match]
  A --> E
  E --> P[Official PDF and page]
```

The initial ranking unit is a whole notice. Each summary carries a PDF page. For term frequency f, document length L, average length m, collection size N and document frequency n, each distinct query term contributes

`ln(1 + (N − n + 0.5)/(n + 0.5)) × 2.5f / (f + 1.5 × (0.25 + 0.75L/m))`.

Rare terms weigh more. Repetition saturates, limiting the advantage of long notices. Index construction happens once per build. At this scale a linear scan is easier to audit than a vector service. Aliases cannot resolve arbitrary paraphrases. See the [server experiment](docs/EVALUATION.md) for BM25, MiniLM, hybrid and reranked results.

## Acceptance walkthrough

|As a student I need to…|Check|
|---|---|
|Find revised USAR dates|See two original-to-revised mappings with different page links|
|Find a paper by code|Search AP-223 and open B.Arch|
|Identify an interview venue|Ask about USBAS and verify the first-page schedule|
|Distinguish deadlines from posting dates|Compare the NET notice issue date and application deadline|
|Restrict search|Select Exams, then ask about the USBAS interview and expect no match|
|Avoid the wrong programme|Ask for MBA counselling and expect no match|
|Check for current material|Ask for latest USAR exams and expect no match, then use Sources|
|Keep a reference|Bookmark a notice and inspect Saved notices|
|Use a phone|Run the offline mobile smoke test and open the sidebar|
|Verify evidence|Open Source details and compare the original GGSIPU PDF and listing|

**Debugging** • For an empty result, inspect tokenization and the scope rules before relaxing any gate. For stale output, compare the bundled index and API data, rebuild, restart and reload. For inaccessible PDFs, mark the evidence unavailable pending review.

**Gate** • Review the proposed source scope and limitations. No automated publication of OCR, deadlines or revisions until individual validation and update tests exist. Suggested commit subject: “Define GGSIPU source contracts and add offline notice prototype”. Continue with [collection and processing](docs/LESSONS.md) and the [review walkthrough](docs/OPERATIONS.md).
