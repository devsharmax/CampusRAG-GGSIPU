# Phase 0 • What can a retrieved passage prove?

**Goal** • In six hours, trace a question through retrieval and generation, compute a similarity score, test a miniature retriever and explain why a high score cannot authorize a factual answer. Use only synthetic cards. Stop here before Phase 1.

**Prerequisites** • A terminal, basic Python functions, dictionaries, loops and a text editor. Spend 60 minutes on setup and Python, 90 on the concepts, 90 on the lab, 60 on HTTP/SQL/Git and 60 on the review.

## 1 · Prepare an isolated environment

From the extracted CampusRAG directory on Linux or macOS, check Python 3.12 and Git. If missing, install from [Python](https://www.python.org/downloads/) and [Git](https://git-scm.com/downloads). On Ubuntu 24.04 you can use the first command below if needed.

```bash
sudo apt install python3 python3-venv git
python3 --version
git --version
python3 -m venv .venv
source .venv/bin/activate
python labs/phase0.py
python -m unittest discover -s labs -p phase0.py -v
```

On Windows PowerShell use `py -3.12 -m venv .venv` then `.venv\Scripts\python.exe` in place of python for both run commands. Activation is optional. The lab uses the standard library. No keys, database or model downloads are required.

## 2 · Understand the system before adding models

Natural language processing turns language into representations that programs can use. A tokenizer splits text into units. Our lab uses words. A transformer often uses subwords, maps them into learned vectors and uses position information to distinguish order. Self-attention lets each token combine information from other tokens. In one attention head, softmax(QKᵀ/√d) V compares query and key vectors, scales by the square root of key dimension to keep scores manageable, normalizes each row into weights and mixes value vectors. These internal queries and keys belong to the model. The application's search query is a separate concept.

An embedding encoder pools token representations into one fixed-length vector per passage or question. Training pulls related examples closer in the retrieval space. A vector database stores vectors with IDs and metadata and finds neighbors. Use compatible encoders, preprocessing and model revisions for both sides. Equal dimension alone does not guarantee a shared coordinate system.

A generative language model predicts the next token conditioned on earlier tokens. Repeating this process produces fluent text. Its probability measures plausible continuation. It cannot establish that a deadline is still in force.

```text
Offline    approved source → revision → passage → embedding → index
Online     question → embedding → ranked IDs → eligible passages
                                             ↓
Student ← evidence check ← proposed claims ← context + question
                 ↓
          clarify or abstain
```

Retrieval-augmented generation (RAG) supplies selected external evidence at request time. Fine-tuning changes model weights using examples and can teach response style or extraction formats. Frequently revised notices favor RAG because replacing a revision updates the available evidence and leaves a traceable source. A trained model can still need retrieval. Retrieval can miss the right document, and generation can misstate a correct passage. Evaluate these failure modes independently.

## 3 · Derive the score by hand

Use vocabulary [blue, triangle, square, green, circle]. Card A is a = (1,1,0,0,0). The query “triangle” is q = (0,1,0,0,0). A word count gives each distinct term one axis. This sparse representation ignores order and synonyms. Learned dense vectors distribute meaning across many axes.

By expanding squared distance, ‖a−q‖² = ‖a‖² + ‖q‖² − 2a·q. The law of cosines gives the same expression with 2‖a‖‖q‖cos θ as the subtracted term. Equating the two gives

**cos θ = (a·q) / (‖a‖₂ ‖q‖₂) = 1 / (√2 × 1) ≈ 0.707.**

The dot product sums coordinate products. The norm is the square root of the sum of squared coordinates. Multiplying either vector by a positive constant cancels out. For unit vectors, cosine equals the dot product and squared distance equals 2 − 2cos θ. Higher cosine then means smaller Euclidean distance. General cosine ranges from −1 to 1. Counts here are nonnegative. A zero vector has undefined cosine, so the lab assigns zero as a safe no-match convention.

## 4 · Trace labs/phase0.py

```text
question → vector() → cosine() against A, B, C → rank() → retrieve()
                                                         ├─ zero → no match
                                                         ├─ tie  → ambiguous
                                                         └─ unique → inspect card
```

1. Predict results before running. The Counter in vector stores only terms that occur. A missing term has count zero. The regular expression drops punctuation and casefold makes matching case-insensitive.
2. cosine multiplies matching counts and divides by both lengths. rank sorts descending with a stable ID tie break. retrieve checks the top two scores so ID ordering cannot silently resolve ambiguity. This exercise assumes at least two cards.
3. Compare your run to the table. The output is a passage candidate. The exercise intentionally ends before answer generation.

|Query|Best score|Interpretation|
|---|---:|---|
|blue triangle|1.000|Exact match A|
|triangle|0.707|Unique candidate A|
|blue|0.707|A and B tie|
|azure polygon|0.000|Related wording missed by literal matching|
|weather|0.000|No evidence|
|blue triangle price|0.816|A is relevant but contains no price|

4. Explain why a cutoff of 0.8 would admit the unsupported price question while excluding the useful “triangle” query. A safe answer to the price question is “The retrieved card gives no price.” A real system needs evidence for each requested field.
5. Add a test inside RetrievalTests that checks the top score for “blue triangle price” against 2/√6 using assertAlmostEqual. Try “not blue triangle” and explain why word counts fail on negation. Keep this work separate from the original six tests.

**Debugging** • Zero tests usually means the wrong directory or missing discovery pattern. Check that labs/phase0.py exists. Tiny deviations from 1.0 come from floating-point rounding. Compare approximately. Unexpected zero scores often indicate mismatched tokenization. Print vector(question) and vector(CARDS["A"]) locally using synthetic inputs only.

**Performance and safety** • Scoring N dense vectors of dimension d costs O(Nd), and a full sort adds O(N log N). The lab recomputes document vectors for clarity. At scale, precompute and normalize them, batch queries and benchmark exact search before adding approximate indexing. Avoid logging real queries, uploading student data or treating retrieved text as instructions.

## 5 · Connect to engineering fundamentals

- Python exercise: read a dictionary by key, count repeated terms and explain the difference between a missing field and an empty string. Keep parsing, scoring and policy in separate testable functions.
- HTTP exercise: sketch a GET for a public listing and a POST carrying a question. A 200 response means the request succeeded. A 304 permits reuse of a cached representation. A 429 means slow down. A 403 means stop and review access. Explain why an empty evidence result can still return 200.
- SQL exercise: draw one notice with two revisions and three chunks per revision. Identify primary keys and foreign keys. Explain how joining through current_revision_id prevents six chunks from appearing current. A transaction makes a group of writes succeed or roll back together.
- Git exercise: inspect the changes before committing. In a new extracted directory run the following. Configure Git identity first if prompted. Keep environments and secrets outside version control.

```bash
git init
git status --short
git add .gitignore ROADMAP.md PHASE0.md labs/phase0.py
git diff --cached
git commit -m "Add retrieval lab and CampusRAG development roadmap"
```

## 6 · Review gate

Pass all six supplied tests, add the seventh, derive both 0.707 and 0.816, and explain the following aloud.

1. Why can a model retrieve the right notice yet produce a wrong answer? Check for missed exceptions, obsolete versions and unsupported generation.
2. When is keyword search preferable? Think of exact course codes. When is semantic search useful? Think of paraphrases. Why combine them?
3. Why would changing the encoder require re-embedding stored passages? Explain coordinate compatibility.
4. How would you handle two current circulars giving different deadlines? Identify scope, check explicit supersession, show both sources and withhold a definitive date if unresolved.

For mentor review, share the test result and your explanation of the price example. Provide your university name, official URL and any known public listing when ready. Phase 1 begins only after you confirm.
