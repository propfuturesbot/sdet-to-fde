# Project 6: answer agents' questions from our help docs

Helios asks: **"Our support agents spend half their day searching the help centre. Can they just ask?"** You
build a knowledge assistant over Helios's help centre (45 HTML articles, 6 policy PDFs, plus two internal
agent-only articles): it parses and chunks the documents, finds the right chunks for a question, answers only
from them with numbered citations, says "I don't know" when the documents do not say, and runs in the browser
as a chat with sources and a feedback button.

You also build the harness that decides whether it can ship: `testkit/rag_eval/`, the eval runner v2 (parser
checks, retrieval hit rate, groundedness, an LLM judge calibrated against human labels, a regression set).

## What is here

| Path | What it is |
|---|---|
| `starter/src/helios_rag/` | where you start: it runs and answers, but three planted bugs give wrong answers |
| `solution/src/helios_rag/` | the finished assistant |
| `tests/` | parsing, chunking, search, permissions, freshness, generation, the eval, the CLI and the chat page |
| `data/internal/` | two internal (agent-only) articles, for the permission lessons |
| `data/cassettes/` | recorded qwen3:4b answers (both trees) and judge verdicts, replayed by the tests |
| `data/embeddings/` | cached nomic-embed-text vectors for every chunk and eval question (both trees) |
| `data/answers-*.json` | the recorded answers with their cited chunks: all 46 questions for the solution (the release candidate), the 16 its tests ask for the starter |
| `data/human_labels.jsonl` | 30 answers scored 1-5 by a person, to calibrate the judge |
| `data/regression.jsonl` | every failure found so far, as a test case |
| `scripts/record.py` | re-record embeddings, answers and verdicts from the real local models |
| `../../testkit/rag_eval/` | the eval runner v2 (testkit tool) and its own tests |

One module per stage of the pipeline:

```
parse.py        HTML (BeautifulSoup) and PDF (pdfplumber) -> Markdown-ish text; the parser report
chunk.py        fixed windows with overlap, or one chunk per heading section; metadata on every chunk
index.py        VectorIndex protocol: InMemoryIndex (NumPy), PgVectorIndex (Postgres); BM25; RRF
embeddings.py   CachedEmbedder: vectors on disk, keyed by a hash of the text
freshness.py    content hashes: re-index changed documents only, delete retired ones
permissions.py  role -> audiences it may read, applied as a retrieval filter
retrieve.py     KnowledgeBase: sync (ingest) and hybrid search; the reranker hook
answer.py       the prompt, citations, the refusal policy, conflicting documents
assistant.py    settings and wiring: corpus + nomic-embed-text + qwen3:4b
app.py          the Streamlit chat;  cli.py  report | index | ask
```

## Run it

Start Ollama with the two models (`make up && make model`, or a local Ollama with `ollama pull qwen3:4b` and
`ollama pull nomic-embed-text`). Start Helios too (`make dev`) if you want the source links to open.

```bash
cd projects/p06-rag
export PYTHONPATH=solution/src          # starter/src for your own version

uv run python -m helios_rag report      # the parser report: chars, headings, tables, warnings per document
uv run python -m helios_rag index       # build the index (embeds only chunks not in the cache)
uv run python -m helios_rag ask "How much is the Team plan on annual billing?"
uv run python -m helios_rag ask "When may I approve a goodwill refund?" --role customer
uv run streamlit run solution/src/helios_rag/app.py     # the chat, on http://localhost:8501
```

Without a model, add `LLM_MODE=replay`: the assistant runs from the recorded answers and cached vectors, for
the questions that were recorded (the eval set). `P06_HELIOS_URL` (default `http://localhost:8000`) is where
source links point; `P06_MIN_SIMILARITY`, `P06_TOP_K` and `P06_FEEDBACK_FILE` tune the rest.

## Test it

```bash
uv run pytest -q projects/p06-rag testkit/rag_eval     # the solution and the eval runner: all pass
uv run pytest -q projects/p06-rag --tree starter        # the starter: the bug-catching tests xfail
uv run playwright install chromium                      # once, for the chat page test (marked `browser`)
```

Tests never call a model: answers and judge verdicts replay from `data/cassettes/`, vectors come from
`data/embeddings/`. A changed prompt is a cassette miss and fails loudly; re-record with
`uv run python projects/p06-rag/scripts/record.py answers` (then `judge`). The pgvector tests run when the course
Postgres is up (`make up`) and skip otherwise. The chat page test skips when Chromium is not installed.

## Measured (solution, replay)

| What | Result |
|---|---|
| Retrieval hit rate (36 questions with sources), hybrid, nomic-embed-text | @1 0.944 (34/36), @3 1.0, @5 1.0 |
| Same, @1: vector only / BM25 only | 0.917 / 0.944 (hybrid fixes different misses of each) |
| Same, offline HashingEmbedder hybrid: @1 / @5 | 0.806 / 0.944 (BM25 alone @1: 0.944: hashed vectors add noise) |
| Unanswerable questions refused (7) | 6 (q41, the EU data centre city, is answered "Dublin": wrong) |
| Off-topic question ("weather in Paris") | refused before any model call (similarity 0.58 < 0.62) |
| Answerable questions answered (36) | 36 |
| Groundedness: mean share of sentences backed by the cited chunk (38 answers) | 0.917 |
| LLM judge (qwen3:4b) vs 30 human labels: exact, within one, Cohen's kappa | 0.567, 0.833, 0.395 (lenient: +0.4 on average) |
| Mean score on the labelled answers, solution vs starter: human / judge | 3.9 vs 3.6 / 4.3 vs 3.7 |

The starter on the same checks: the parser report warns on `pricing-and-plans.pdf` and finds no tables,
0 of 7 unanswerable questions refused, Team SSO answered "No" (stale article), groundedness 0.36.

## Concepts in this project

**BM25, by hand.** Keyword search scores a chunk by each query term's rarity (idf) times a saturating term
frequency, normalised by chunk length: `idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * len / avg_len))`.
k1 = 1.2 stops the tenth "refund" counting ten times; b = 0.75 stops long chunks winning by size. An inverted
index (term -> {chunk: count}) means a query touches only its own terms' postings, not every chunk.
`index.py`, `BM25.search`. Exact header names and codes (`X-RateLimit-Reset`, `idempotency_conflict`) are
where it beats vectors; the tokenizer keeps them whole (`_TOKEN`).

**Reciprocal rank fusion.** BM25 scores and cosine similarities are on different scales, so adding them means
nothing. RRF uses positions only: `score = sum 1 / (60 + rank)` over the rankings, so a chunk both searches
put near the top beats one only a single search loves. O(m log m) for m candidates. `index.py`,
`reciprocal_rank_fusion`; the hybrid search that uses it is `retrieve.py`, `KnowledgeBase.search`.

**Cosine similarity and brute force vs ANN.** Vectors are stored as unit vectors, so cosine similarity is a
dot product and one matrix-vector product scores every chunk: O(n·d), here 188 chunks × 768 dimensions, well
under a millisecond, and exact. Approximate nearest-neighbour indexes (HNSW, IVF; pgvector has both) are
sub-linear but can miss; they pay off at millions of rows, not at a thousand. `index.py`, `InMemoryIndex.search`:
`scores = self._matrix @ _unit(query)`.

**Heaps for top-k.** Keeping the k best of m scores with `heapq.nlargest` is O(m log k); sorting everything is
O(m log m). With k = 5 or 20 and m in the hundreds the difference is small, but it is the right habit (and the
same idea as a database's top-N sort). `index.py`, `BM25.search` and `InMemoryIndex.search`.

**Filters before top-k.** A metadata filter (audience, category, document) must run before the top k are
picked, or a filter can leave you with fewer than k results, or none. In memory, `allowed` is computed first;
in Postgres the filter is a `WHERE` clause ahead of `ORDER BY ... LIMIT`. `index.py`, both `search` methods.

**Interfaces with Protocols.** `VectorIndex` (in memory or pgvector), `Embedder` (nomic, hashing, cached),
`ChatClient` (real, replayed, fake) and `Reranker` are `typing.Protocol`s, injected into `KnowledgeBase` and
`Assistant`. Tests swap in the offline `HashingEmbedder` and a `FakeChat`; the pgvector test checks the
database index returns exactly what the in-memory one does. `retrieve.py`, `KnowledgeBase`.

**Two embedders, on purpose.** `OllamaEmbedder` (nomic-embed-text) is a neural model: "money back" lands near
"refund". `HashingEmbedder` hashes words into a vector, so it only sees shared words; it needs no model, which
is what unit tests want. Measured on the eval set, hybrid @1: nomic 0.944, hashing 0.806.
nomic expects task prefixes (`search_query: `, `search_document: `). `assistant.py`, `NOMIC_PREFIXES`.

**A pipeline of small stages.** Parse, chunk, embed, index, search, fuse, (rerank), prompt, answer, check:
each is one function or class with one job, so each can be tested on its own (the parser on PDFs, retrieval by
hit rate, generation with fixed chunks) and replaced on its own (pgvector for NumPy, a reranker in the hook).

**Parsing decides everything after it.** pypdf returns the pricing table as loose words; once flattened,
"$49 $39" no longer says which is monthly and which annual, and no retriever or model can recover it.
pdfplumber gives cell boxes; merged header cells are combined into one header row
("Price per agent per month / Billed annually") and every table is emitted as Markdown rows, kept whole by the
structure chunker (`chunk.py`, `_pack` repeats the header on every piece). `parse.py`, `table_to_markdown`.
The parser report (`python -m helios_rag report`) is where this shows first.

**The ingestion pipeline and freshness.** `KnowledgeBase.sync(docs)` is the whole ingestion: it compares a
SHA-256 content hash per document with what is indexed, re-embeds only new and changed documents, and removes
retired ones from both indexes. Two set differences and a lookup per document, O(n). `freshness.py`,
`plan_sync`; `retrieve.py`, `KnowledgeBase.sync`. The embedding cache uses the same idea per chunk.

**Permission filtering before retrieval.** A customer must never see the internal goodwill-refund limits. The
role becomes a retrieval filter (`permissions.py`, `audience_filter`), so an internal chunk is never a
candidate and cannot reach the prompt. Filtering the answer afterwards is too late: the model has already read
it and can paraphrase it. Unknown roles get public documents only (fail closed).

**The refusal policy.** No fluent answer without support. The assistant refuses before calling the model when
the best cosine similarity is below 0.62 (measured: off-topic questions score 0.49-0.59, the lowest answerable
one 0.67), and after it when the model says it does not know or cites no source it was given.
`answer.py`, `answer_question`. Citations to source numbers that were never given are dropped
(`parse_citations`).

**Conflicting documents: newest wins, and says so.** Two articles disagree on the refund window (14 vs 30
days). Sources are ordered newest first with their dates and versions, and a source older than another
document in the same category is labelled `OLDER than [n]`, so even a 4-billion-parameter model follows the
current policy and mentions the old one. `answer.py`, `order_sources` and `newer_source`.

**Evaluation as a release gate.** Each layer is measured on its own (parser checks, hit rate, groundedness,
judge score), the judge is trusted only as far as it agrees with people (exact, within-one, Cohen's kappa), and
every failure becomes a regression case that runs first. The numbers above are tests with thresholds, so a
change that makes the assistant worse fails CI. `tests/test_p06_eval.py`, `testkit/rag_eval/`, and the
go/no-go in `course/p06/go-no-go.md`.

**Reranking, in outline.** A cross-encoder reads the question and each candidate together and re-sorts the
top 20; better than either search alone, at one model call per candidate. `retrieve.py` has the `Reranker`
hook and calls it after fusion; none is shipped, because hit rate @3 is already 1.0, and a reranker should be
added when the eval shows it helps, not before.
