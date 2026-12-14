# Project 5: tag and summarise every ticket, without sending customer data out

Helios asks: **"Tag and summarize every ticket, without sending customer data out."** You build a classifier
(one of eight topics, a suggested priority, the language) and a one-to-two sentence summariser on a small local
model, a service that streams summaries to the browser, and a batch run over the whole backlog. Personal data
(emails, phone numbers, order ids, card numbers, names) is masked before any text reaches a model and restored
only in what an agent reads.

You also build the harness for it, in `testkit/eval_runner/`: an eval runner (golden set, scorers, repeated runs,
cost and latency, a diff between two runs) and a personal-data scanner for prompts and logs.

## What is here

| Path | What it is |
|---|---|
| `starter/src/ticket_ai/` | where you start: it runs and tags English tickets well, but three planted bugs |
| `solution/src/ticket_ai/` | the finished classifier, summariser, service and backlog run |
| `data/golden.jsonl` | the golden set: 50 seeded tickets in five languages plus 7 hard cases (`scripts/make_golden.py`) |
| `tests/` | unit tests with fake models, and tests that replay recorded answers of the real models |
| `tests/cassettes/` | the recorded answers (`scripts/record.sh` records missing ones against Ollama) |
| `../../testkit/eval_runner/` | the eval runner and the PII scanner (test kit tool), a promptfoo config, a DeepEval example |

One module per job:

```
redact.py        Redactor: typed placeholders before the call, restore after (also for streams)
prompts/         classify.v1.md, summarize.v1.md: prompts as versioned files, load_prompt(name, version)
classify.py      TicketTag (label is a Literal of the eight topics) via llmkit.complete_json
summarize.py     summarize() and stream_summary(), restored for the agent
routing.py       Router: qwen3:1.7b first, qwen3:4b when the answer is invalid or unsure
cache.py         CachingClient (exact, LRU) and SemanticCache (per account)
pipeline.py      TicketAI (router + cache + summariser) and run_backlog() -> JSONL
service.py       FastAPI: POST /classify, POST /summarize, GET /summarize/stream (SSE, with TTFT)
tickets.py       Ticket, and SqliteTickets reading Helios's helpdesk.db
models.py        which model answers (env), optionally behind a cassette
evaluate.py      tasks for the eval runner: small, strong, routed
with_presidio.py then the tool: the same redaction with Microsoft Presidio (optional)
```

## Run it

You need the seed (`uv run helios seed` writes `data/generated/helpdesk.db`) and the two models in Ollama
(`ollama pull qwen3:1.7b && ollama pull qwen3:4b`, or `make model`). From the repository root:

```bash
export PYTHONPATH=projects/p05-classify/solution/src     # starter/src for your own version
uv run python -m ticket_ai -v backlog --limit 20          # results/backlog.jsonl, one line per ticket
uv run python -m ticket_ai serve                          # http://localhost:8105/docs
curl -N 'localhost:8105/summarize/stream?ticket_id=10038' # watch the summary arrive, then the timings
```

Point it at another OpenAI-compatible endpoint with `LLM_BASE_URL` and `LLM_API_KEY`, and pick models with
`P05_SMALL_MODEL` and `P05_STRONG_MODEL`.

## Evaluate it

```bash
export PYTHONPATH=projects/p05-classify/solution/src
G=projects/p05-classify/data/golden.jsonl
# replay the recorded answers (free, no model needed):
LLM_MODE=replay uv run python -m eval_runner run $G --task ticket_ai.evaluate:small --scorer exact \
  --scorer in_set --labels login,sso,billing,refund,integration,bug,data,howto --out runs/small.json
LLM_MODE=replay uv run python -m eval_runner run $G --task ticket_ai.evaluate:routed --out runs/routed.json
uv run python -m eval_runner diff runs/small.json runs/routed.json     # what got better, what got worse
# against the live models, five runs per case to see the variance:
uv run python -m eval_runner run $G --task ticket_ai.evaluate:small --repeats 5
# and the logs and prompts must hold no personal data:
uv run python -m eval_runner scan-pii logs/
```

## Test it

```bash
uv run pytest -q projects/p05-classify testkit/eval_runner   # the solution and the eval runner: all pass
uv run pytest -q projects/p05-classify --tree starter         # the starter: the bug-catching tests xfail
projects/p05-classify/scripts/record.sh                       # record missing model answers (needs Ollama)
```

Tests never call a model: the ones that need real answers replay them from `tests/cassettes/`. A changed prompt
is a new request, so its test fails with `CassetteMiss` until you record it; it never silently calls a model.

## Concepts in this project

**Tokens, and what a call costs.** A model reads and writes tokens (word pieces), and a hosted model charges
per token in and out. Every `ChatResult` carries `input_tokens`, `output_tokens` and `latency_ms`, and the eval
runner prices each call from a table (`testkit/eval_runner/src/eval_runner/cost.py`, `call_cost`). Qwen3
"thinks" before it answers, and those hidden tokens are billed as output: the 4B model writes about three
times as many tokens as the 1.7B one for the same label.

**Temperature.** Temperature 0 makes the model pick its most likely token every time, so the same request gives
(almost always) the same answer: what tagging wants. The eval runner still runs each case several times
(`--repeats`) and reports the agreement rate (`runner.py`, `run_case`: the most common answer's count divided
by the number of runs), because "almost always" has to be measured, not assumed.

**Structured output, and why valid JSON is not a right answer.** `complete_json` asks for JSON matching the
`TicketTag` schema, validates it with Pydantic and gives the model one repair turn. The schema is the guard:
`label: Label`, a `Literal` of the eight topics (`classify.py`), so `{"label": "other"}` is valid JSON that fails
validation. With `label: str` it would sail through into every dashboard. Whether the label is *correct* is the
eval runner's job, not the schema's.

**Redaction at the boundary.** Every path to a model goes through `Redactor.redact` first (`classify.classify`,
`summarize._prepare`), so no caller can forget it. Each value gets a typed placeholder, the same value the same
placeholder (a dict from value to placeholder: O(1) reuse), and the mapping stays in the process. The regexes
run strictest-first (`PATTERNS` in `redact.py`): a card number is claimed before the phone pattern can eat its
first ten digits. `restore_stream` holds back text after an unclosed `[`, so a placeholder split across two
streamed chunks is still restored. Regexes miss what they were not written for (names, other countries' phone
formats); `with_presidio.py` shows the tool that adds a named-entity model, at the cost of a large dependency.

**Never log raw text.** Logs are copied to more places than any database. `classify` logs the ticket id, the
account and the *redacted* text, never the prompt as received. The PII scanner (`pii_scanner.py`) reads logs and
prompts with the same patterns and fails on any hit; its findings are masked (`d***@example.com`) so the report
does not leak again.

**Prompts as versioned files.** `prompts/classify.v1.md` is loaded by name and version (`load_prompt`, cached
with `functools.cache`). A change is a new file, `classify.v2.md`, reviewed like code and compared with v1 by
`eval_runner diff` before it ships. The prompt text is part of every request's cache and cassette key, so an
edited v1 shows up at once as `CassetteMiss`.

**Model routing.** `Router.classify` asks qwen3:1.7b first, without a repair turn, and escalates to qwen3:4b when
the answer fails validation or its confidence is below `min_confidence`. `Routed.model` records which model
answered and `Routed.reason` why it escalated, so the eval runner can report the escalation share next to the
accuracy. Self-reported confidence is a weak signal (small models are often sure and wrong), which is why the
threshold is chosen from the golden set, not guessed.

**Interfaces and dependency injection.** Everything takes a `ChatClient` (a `typing.Protocol` from llmkit): the
real client, a cassette (`ReplayClient`), the cache (`CachingClient`, a decorator around another client) and the
tests' `FakeClient` spy are interchangeable. The service takes its `TicketAI` and a `TicketSource` in
`create_app`, so tests pass fakes and production passes the real ones.

**Strategy scorers.** `ExactMatch`, `NormalisedMatch`, `FuzzyMatch` and `LabelInSet` each have one method,
`score(expected, actual) -> float`; the runner never asks which kind it holds. Fuzzy matching is for free text
only: it gives "billing" against "login" a score of 0.5 (`test_eval_runner_core.py`, `test_scorers`).

**An exact prompt cache with LRU eviction.** `CachingClient` keys answers by a hash of the whole request
(llmkit's `request_key`), in an `OrderedDict`: a hit calls `move_to_end`, an insert past `maxsize` calls
`popitem(last=False)`, both O(1). An exact key is safe to share: a hit is the answer to exactly the text sent.

**A semantic cache, and when it is unsafe.** `SemanticCache` reuses an answer when a new ticket's embedding has
cosine similarity >= the threshold with a stored one. Cosine similarity is a dot product over two norms, O(d)
for d dimensions (`llmkit.cosine`), so a lookup is O(n·d) over the n entries it searches. It is safe for a topic
label; it is unsafe for summaries or decisions ("I can't log in" and "I can log in" embed almost the same, and
after redaction every "refund for [ORDER_1]" is identical) and across customers. Entries are kept per account
(`self._by_account[account_id]`), so another account's answer is never even compared.

**Streaming and time to first token.** A summary that takes eight seconds feels slow if the screen is blank for
eight seconds and fast if the first words appear after one. `GET /summarize/stream` sends each chunk as a
server-sent event (`data: {"text": ...}`, JSON so a newline cannot break the framing) and ends with
`event: done` carrying `ttft_ms` and `total_ms` (`service.py`, `_events`). It takes a ticket id, never ticket
text: a GET's query string lands in access logs.

**Write results without personal data.** `run_backlog` writes the summary as the model wrote it, with
placeholders (`pipeline.result_row`), one JSON line per ticket as it goes, so a crash keeps the work done and the
file can be shared. Only what an agent reads on screen is restored.
