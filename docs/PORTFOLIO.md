# Presenting UniQuery-RAG

## Project explanation

A student who searches for “revised exam” still needs to find the right programme, paper code and row. UniQuery-RAG narrows the search to reviewed GGSIPU notices and shows the original page beside the answer. A search for an unsupported programme should leave the student with a clear indication of the gap.

The project includes a React interface, a FastAPI service, a PostgreSQL catalog and a scheduled collection worker. A reviewer checks new PDF content before publication. Keyword search preserves exact codes. Sentence embeddings help with alternate wording. The server combines rankings and returns approved excerpts, with an optional language model for passage selection. A separate browser-only version demonstrates the search experience offline.

## Three-minute recording script

Start with the [server build](../README.md#docker-quick-start) on the bundled snapshot. Hide the terminal history, browser profile and unrelated tabs. Check the original PDF link before recording. If the university has changed the file, stop and update the example.

|Time|On screen|Narration|
|---|---|---|
|0:00–0:20|[Home screen](server.png), notice count and upload date|“I built UniQuery-RAG to answer a narrow question. Which row in a university notice applies to me? This independent demo covers 30 selected GGSIPU notices. It cannot confirm the latest schedule.”|
|0:20–0:55|Ask “When are the revised USAR B.Tech exams?” Open Source details and page 2.|“This notice has two groups of rescheduled papers. The second page lists ARD305. I can check the batch and time in the original table. The issue date, upload date and exam date describe three different events.”|
|0:55–1:15|Ask “When is MBA counselling?”|“The collection includes an MPO counselling notice. It would be misleading to give that date to an MBA student. Here the service tells me it lacks a verified match.”|
|1:15–1:35|Open all notices, search AP-223, save the match. Show [mobile view](offline.png).|“A student who knows the paper code can search directly and save the notice on this device. The standalone file works offline for this snapshot. Original PDFs still require a connection.”|
|1:35–2:05|Show [the review draft](review-example.json) next to [page 1 of the scan](https://www.ipu.ac.in/Pubinfo2027/nt181226144902_827dd428a25d491a.pdf#page=1).|“During collection, OCR mistook PES 901 for PES 904. That single digit would change the course. This is why extracted text waits for review. The reviewed snapshot includes the corrected code.”|
|2:05–2:35|Show the README diagram and [results](EVALUATION.md).|“Exact codes favor keyword matching. Alternate wording can benefit from embeddings. I combined both rankings. On the 46 answerable development questions, reranking increased mean reciprocal rank from 0.953 to 0.967 and added about 279 milliseconds to the median search time.”|
|2:35–3:00|Show the GitHub Actions checks, then return to the citation.|“The tests also cover 18 unsupported questions. Before a student rollout I would collect independent questions, monitor updates and test withdrawals under load. The most important output is the page a student can verify.”|

## Six-slide talk outline

1. Introduce the student problem and show the offline phone view.
2. Compare ARD205 and ARD305 in the [revised USAR date sheet](https://www.ipu.ac.in/Pubinfo2027/nt091226113849_7de0cdcfcc67e5e9.pdf). Ask the audience which page supports each answer.
3. Show the PES 901 OCR failure and describe the pending, approved and withdrawn states.
4. Trace a question through scope checks, ranking, excerpt selection and page verification.
5. Compare MRR with median retrieval time. Explain why hybrid search is the default.
6. Distinguish development results from independent validation. Name the checks that would block rollout.

## Résumé bullets

Use the statements that reflect the work you can personally explain and reproduce.

- Built a React and FastAPI university notice search application with a versioned PostgreSQL catalog, page-level PDF citations and a standalone offline demo.
- Combined BM25 with CPU-based MiniLM embeddings and evaluated four ranking approaches on 46 answerable development questions and 18 unsupported queries across 30 notices.
- Implemented incremental PDF ingestion, OCR review, withdrawal handling and GitHub Actions checks covering API behavior and desktop and mobile browser flows.

## Interview questions

**Why use retrieval for this problem?** A timetable is versioned evidence. Replacing a database record and rebuilding the index makes changes auditable. A model trained to remember dates would still need a reliable way to retract them.

**Why keep two rankings?** The string ARD305 carries specific meaning that an embedding may dilute. A paraphrase may share few lexical tokens. Rank fusion lets both methods contribute without comparing raw BM25 and cosine scores directly.

**Why can a system with perfect recall@5 have precision@5 of 0.20?** Every positive question has one labeled relevant notice. One correct item in five fills the entire available recall while contributing one fifth to precision. The first position and the actual returned page matter separately.

**What prevents hallucinated links?** The selector can only propose passage indexes. The service validates them and constructs links from stored URLs and page numbers. A reviewer can still make a transcription error, and the source can change after approval.

**What if the university replaces a PDF at the same URL?** On a recheck, a changed digest forces review. A new generation invalidates the in-memory index. Before returning an answer the service checks for a changed generation. Between polls, there is still a freshness gap. An offline copy cannot be recalled.

**Why keep PostgreSQL when a vector store exists?** The approval history and review state need transactions. The index is disposable. A restored database can regenerate vectors. At this scale exact search also makes backend comparisons simple.

**Why avoid automatic summarization of a scanned table?** An accurate sentence about the wrong row can mislead. A reviewer must match paper code, batch, date, slot and row before publishing a summary.

**How would you scale?** First measure collection lag, review capacity, per-query SQL work and memory. Move to selective database reads and filtered vector queries when the full-catalog approach becomes expensive. Compare approximate retrieval against exact search. Add shared throttling and a cache keyed by generation, filters, question and prior notice if measurements justify it.

**What would you test next?** Freeze the current version. Ask independent reviewers for unseen questions about conflicting notices, mixed-language dates and missing programmes. Mark a wrong deadline as a release blocker even when aggregate recall is high.
