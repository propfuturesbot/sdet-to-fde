# Project 6: instructor notes (the help-docs assistant)

The starter (`projects/p06-rag/starter/src/helios_rag/`) is the solution with three planted bugs. Everything
else is identical: `diff -r solution/src starter/src` shows only `parse.py` (the PDF path) and `answer.py`
(ordering, prompt, refusal). The starter runs, indexes, answers and shows sources; its answers are wrong
in exactly the ways the Part 6 "Seeded bug" lessons need.

## The planted bugs

| Bug (marker) | Where | What the starter does | The fix |
|---|---|---|---|
| `table-flattened` | `parse.py`, `parse_pdf` | reads PDFs with pypdf's `extract_text()` only. The pricing table comes out as `Team $49 $39 Up to 50 10,000 120 ...` under two loose header lines, wrapped cells split across lines, no headings: nothing says which price is monthly and which annual. The parser report warns `prices but no table` for `pricing-and-plans.pdf` and shows 0 tables for `sla-by-plan.pdf` | pdfplumber `find_tables()`: combine the two-row merged header into one header row per column, emit Markdown rows, skip text lines inside table boxes, rebuild reading order by `top`; headings from bold text larger than the body |
| `stale-doc-wins` | `answer.py`, `order_sources`, `source_header`, `SYSTEM` | sources stay in retrieval order with no dates or versions, and the prompt says nothing about disagreement. For "I bought an annual plan 20 days ago. Can I still get a full refund?" the 2025 article (14 days) sits among the 2026 policy chunks with nothing to tell them apart | newest first, `(updated YYYY-MM-DD, version N)` on each source, `OLDER than [n]` on a source when a newer document in the same category is present, and a rule in the system prompt to follow the newer one and say so |
| `unsupported-answer` | `answer.py`, `answer_question` (and the "I don't know" line of `SYSTEM`) | always calls the model and returns whatever it says, cited or not; no similarity threshold; the prompt never offers "I don't know". Off-topic and unanswerable questions get fluent, confident answers | refuse before the model when the best cosine similarity < 0.62; refuse after when the model says it does not know or cites no source it was given (`parse_citations` drops numbers out of range) |

## Which tests catch which bug

| Bug | Tests (in `projects/p06-rag/tests/`) | Lesson |
|---|---|---|
| `table-flattened` | `test_p06_parse.py`: `pricing_table_keeps_rows_and_columns`, `pdf_tables_pass_the_parser_checks`, `the_chunk_with_a_price_still_says_which_price_it_is`, `parser_report_has_no_warnings` | "Parsing tables in PDFs", "How a parsing failure silently breaks retrieval", "Inspecting what the parser produced", "Seeded bug: the table parsed into nonsense", "Testing parsing on its own" |
| `stale-doc-wins` | `test_p06_answer.py`: `the_newest_document_is_listed_first`, `the_prompt_shows_dates_and_flags_the_older_document`; `test_p06_eval.py`: `the_newer_sso_article_wins` (replayed qwen3:4b); `test_p06_regression.py`: `regression_case[q36]` | "Seeded bug: stale and contradictory documents", "Critical thinking: fluent but from the wrong document" |
| `unsupported-answer` | `test_p06_answer.py`: `weak_retrieval_refuses_without_asking_the_model`, `an_answer_that_cites_nothing_is_refused`, `the_model_saying_it_does_not_know_is_a_refusal`; `test_p06_eval.py`: `unanswerable_questions_are_refused`, `an_off_topic_question_is_refused`; `test_p06_regression.py`: `regression_case[q37]`, `regression_case[x03]` | "Saying I don't know", "Seeded bug: an answer with no supporting source", "Critical thinking: what it should say when it does not know" |

Results: solution 66 passed, 2 xfailed (the two `known_in` regression cases), 2 skipped (pgvector without
Postgres; both pass against `pgvector/pgvector:pg17`); starter 52 passed, 16 xfailed (15 bug catchers + q41),
2 skipped; `testkit/rag_eval` 23 passed. About 4 s each, no network. The chat page test (`browser`) is one of
the passed when Chromium is installed.

What students see on the starter, replayed: q34/q35 still come out right (the model happened to prefer the
v3 chunks), so the refund questions alone do not reveal `stale-doc-wins`; q36 does ("No, a workspace on the
Team plan cannot use SAML single sign-on currently", then a contradicting sentence). Every unanswerable
question gets a fluent "the provided sources do not mention..." with five unrelated citations; q41 says the
EU region "is hosted in Dublin" and q43 prices Business at "$79 per agent per year".

## Things worth pointing out in class

- **The HTML table hides the PDF bug.** `plans-overview` carries the same prices in a clean HTML table, so the
  starter still answers "Team on annual billing?" correctly when that article is retrieved. Retrieval hit rate
  stays high on the starter; only the parser checks catch the bug reliably. That is the "silently breaks"
  lesson: end-to-end answers are a weak test of a parser.
- **The prompt fix alone was not enough.** Ordering newest first plus a "follow the newer source" rule still
  let qwen3:4b answer "14 days, so no" to the 20-days-ago question. The explicit `OLDER than [1]` label on the
  stale source is what fixed it. Show both prompts side by side; it is a good "small models need it spelled
  out" moment.
- **The judge is a model too.** It gave the starter's self-contradicting q36 answer a 5 (human: 2) and was
  lenient on incomplete answers (q04, q07: human 3, judge 5). Kappa 0.395. See `course/p06/go-no-go.md`.
- **Near misses** (`q41` EU city, `q43` Enterprise plan) are the hardest refusals: retrieval finds something
  related, and the model wants to be helpful.

## The harness (testkit/rag_eval)

| Module | Lesson |
|---|---|
| `parser_checks.py` | "Eval runner v2: parser output checks" |
| `retrieval.py` (`hit_rate_at_k`) | "Testing retrieval on its own", "Eval runner v2: retrieval hit rate" |
| `groundedness.py` | "Groundedness checks" |
| `judge.py` (`RUBRIC`, `judge_answer`) | "An LLM judge with a rubric", "Fixing a judge that disagrees" |
| `calibration.py` (exact, within one, kappa) | "Calibrating the judge against human labels", "Critical thinking: is the judge trustworthy" |
| `regression.py` (`RegressionSet`, `run_cases`) | "A regression set from past failures" |

## Recording

Everything a test needs from a model is on disk: `data/cassettes/answers.jsonl` (qwen3:4b, both trees),
`data/cassettes/judge.jsonl` (qwen3:4b as judge), `data/embeddings/nomic-embed-text.npz` (every chunk of both
trees and every question). Changing a prompt, a chunker or a parser makes replay fail with a cassette or cache
miss; rerun `scripts/record.py answers` then `judge` with Ollama up. Recording both trees took about an hour on
a shared laptop GPU (qwen3:4b thinks before answering: 300-2,000 tokens per question).
