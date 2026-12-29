# UniQuery-RAG evaluation

**Decision** · Use hybrid retrieval with reviewed extracts for a limited demonstration. The cross-encoder improved mean reciprocal rank by 0.0145 but added about 112 ms to median search time. Keep the review queue. An OCR error in a real exam code illustrates why the system needs it.

## Reproduce the checks

With the project requirements and retrieval models installed, run `python -m eval.run` from the repository root. This runs 64 seed questions plus 30 [timetable cases](../eval/exams.yaml), using a temporary database and local models with generation disabled. Open [report.html](../eval/report.html) locally to filter cases or read [results.json](../eval/results.json). Both files are replaced on each run. GitHub Actions runs the local suite and retains both files even when the evaluation fails.

Use `python -m eval.run --live` for six additional read-only requests to the public question endpoint. These repeat six timetable cases and measure client round-trip time. After the two-month window closes, old references can stop matching. Review the official source and its applicable revision before updating a dated label. Never restore expired notices to satisfy a benchmark.

### Timetable checks

The [paper references](../eval/exams.py) use specific rows from the USAR revision, MCA SE, BBA CAM and USICT schedules. A simulated adapter returns matching structured records. Synthetic variants test a partial revision, disagreement, a pending correction, automatic extraction, a changed snapshot and a database outage. The six live cases exercise the deployed API separately. No documents are uploaded or modified by the evaluator.

A positive timetable check compares the complete answer lines irrespective of ordering, the exact multiset of paper fields, the row-to-page association, official URL, confidence label and SQL route with zero generation tokens. Intentional wording changes can require updating the expected template. A negative check requires a refusal without a paper claim or asserted date. The 28 local abstention cases are a subset of the 94 checks. Each failure is listed in the JSON. The command exits unsuccessfully on any case failure, a failed relative-date probe or raw hybrid recall@5 below 95%.

The run recorded here passed 94 local checks and 6 repeat API probes. The six live requests took a median 4.46 seconds including networking. This small development set does not test free-form Groq reasoning, OCR accuracy, ingestion completeness or all real student queries.

## Seed retrieval experiment

[64 development questions](../eval/cases.json) refer to [30 selected university notices](../data/notices.json) in generation `6d6d9067abd2e1d10b97`. Each positive row identifies the question, expected notice, PDF page and a required answer fragment. A null notice means there should be no claim. The authors used these questions during development. The sample is small, deliberately chosen and subject to tuning bias. It cannot estimate campus-wide accuracy.

[The harness](../eval/run.py) creates a temporary SQLite database and loads the seed documents. The ranking experiment requests raw results for 46 answerable questions with the same preprocessing. It relaxes several eligibility rules to expose ranking errors. The policy experiment calls the hybrid service on all 64 questions with normal safeguards. The recorded run used local CPU inference, exact vectors and no external model endpoint. See [the machine-readable results](../eval/results.json).

|Search mode|Precision@5|Recall@5|MRR|NDCG@5|Median search time|
|---|---:|---:|---:|---:|---:|
|BM25|0.20|1.00|0.9511|0.9636|0.18 ms|
|MiniLM cosine|0.1870|0.9348|0.9002|0.9027|1.61 ms|
|Hybrid rank fusion|0.20|1.00|0.9529|0.9651|1.63 ms|
|Hybrid + cross-encoder|0.20|1.00|0.9674|0.9759|113.79 ms|

Each question has one labeled relevant notice. At rank r, a hit in the first five contributes 1/5 to precision, 1 to recall and 1/log₂(r+1) to normalized discounted cumulative gain. At rank six or worse those contributions are zero. MRR averages 1/r over questions with zero for missing answers. Thus 0.20 is the maximum precision@5 here. Measure precision on the returned evidence separately. Small timing differences can reflect noise in a single run.

**Chunk size experiment** · At 40 words with eight words of overlap, 69 chunks gave a first-ranked hit on 41/46 questions. The 80/0 and 120/18 splits produced 49 and 48 chunks respectively with 42/46 first-ranked hits each. The two larger settings often produce identical text for these short summaries. Test again on longer records before choosing parameters for a larger collection.

## Answer checks

|Question|Observed result|How to interpret it|
|---|---|---|
|Did the response include the reference fragment on the specified page?|46/46|A proxy for answer relevance. Extra or misleading statements require human scoring.|
|Did the service withhold unsupported answers?|18/18|Zero claims in the negative cases, including near-miss programmes.|
|Was the target notice in the answer context?|Recall 1.00, precision 1.00|Recall averages target inclusion per positive question. Precision counts correct returned sources across questions.|
|Did each claim point to the labeled page?|1.00|ID, page and catalog URL plus page fragment matched. The test cannot detect an externally replaced PDF.|
|Was each claim copied from its approved page summary?|1.00|No generated wording outside approved summaries. A summary itself could contain a human transcription error.|
|Did relative dates include the expected ID or return nothing when required?|4/4|Fixed local dates for tomorrow, today, next week and a future empty date. This check allows additional hits in positive cases.|

The measured unsupported response rate on the negative subset was 0/18. A semantic hallucination rate for arbitrary questions remains unknown. Consider a question about a real programme with a previously unseen condition. Returning a true but irrelevant passage can still mislead a student.

## Latency and cost

The hybrid service took a median **4.49 ms** and p95 **6.17 ms** in process after index initialization. An earlier local HTTP check on the original 11-notice pilot sent five repeated question types across five concurrent clients. All 200 responses included claims, with zero throttles or server errors and **49.88 ms p95** among successful replies. The local request cap was raised for this isolated check. This does not measure internet latency, cold start, unique workloads or sustained capacity.

The model API charge in this configuration was USD 0 per query. CPU, hosting, storage, network and reviewer time remain real costs. With a paid selector, multiply input and output tokens by their respective prices per million, add and divide by one million. Record fallbacks separately.

## Coverage across the 30 notices

Each [reviewed notice](NOTICES.md) has at least one positive question with an expected answer fragment and PDF page. Python and JavaScript regression tests check these targets and the unsupported questions. A separate check called the running PostgreSQL-backed API for each notice and compared all 30 stored digests with downloaded PDF bytes. The full list returned 30 sources and 48 passages. The interview query returned six schools. The deadline query returned six notices with explicit deadline metadata. These checks do not measure how completely the summaries cover each PDF.

A synthetic later approval pushed the oldest notice out of the 30-record search window. Withdrawing the synthetic approval restored the previous list without deleting SQL history. Browser checks covered the desktop server and mobile standalone file.

## Earlier pilot checks

- Two bounded collection runs inspected the first page of each of four public feeds. Each found 70 eligible listing links. Four selected PDFs entered review on the first run and four were unchanged on the repeat. No fetch errors occurred. That test used a separate database. The expanded snapshot now includes the reviewed PES 901 example.
- On the [research methodology paper](https://www.ipu.ac.in/Pubinfo2027/nt181226144902_827dd428a25d491a.pdf#page=1), OCR returned PES 904. The PDF shows **PES 901**. In an isolated review exercise the corrected record was visible only after approval. The erroneous code stayed unavailable and withdrawal removed the corrected result.
- A local llama.cpp trial with Qwen2.5 0.5B Instruct Q4_K_M produced a valid selection for USBAS but also chose an unsuitable passage in another trial. The server protects the highest-ranked passage and validates selections. This trial does not establish a benefit from the optional model.
- A PostgreSQL backup restored the 11 records in a separate database. The seed instance had no downloaded blobs. Include populated private archives in a separate recovery drill before rollout.

## Reproduce and challenge the results

Follow the [development setup](../README.md#development-setup) with both ONNX models. Use a clean shell without an external LLM or vector backend configured. The evaluation rewrites eval/results.json. Review changes before committing them.

```bash
python -m unittest discover -s tests -v
python -m eval.run
# On an isolated local development server with port 8317 free
REQUESTS_PER_MINUTE=300 python -m uvicorn api:app --port 8317 --no-access-log
# From another activated terminal
python -m eval.load
```

Before a student pilot, freeze the corpus and code, then obtain at least 100 unseen questions from independent reviewers. Include Hindi paraphrases, timetable exceptions, ambiguous codes, cancellations, conflicts, revoked URLs and unanswerable requests. Split by notice family and time so a revision cannot leak into training examples. Two readers should independently verify dates, audience, completeness and each claim against the actual PDF. Resolve disagreements, report category counts and confidence intervals, and block publication on any unsupported deadline or withdrawn notice. Retain failed cases as regressions and reserve a fresh set for the next release.
