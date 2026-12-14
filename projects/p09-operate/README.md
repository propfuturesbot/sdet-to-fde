# Project 9: run the assistant in production

Helios asks: **"It works in the demo. Now run it for all sixty of our customers, tell us what it costs, and
wake someone before we notice a problem."** You take the ticket assistant of projects 5 and 6 (tag tickets with
a small model and escalate to a strong one; draft replies for agents, streamed) and operate it: traces,
metrics and logs for every model call, cost per customer and per feature with spend limits, a per-customer
draft cache, a streaming endpoint load-tested on time to first token, feedback and edits turned into golden
cases, alert rules over sliding windows, a canary check and an eval gate that blocks a release.

The reusable checks are a test kit tool, `testkit/ops_check/`: alert evaluation, load-test thresholds on
Locust's stats, the eval gate, and the weekly quality report, with a CLI (`python -m ops_check`).

## What is here

| Path | What it is |
|---|---|
| `starter/src/helios_ops/` | where you start: it runs and serves, with three planted bugs |
| `solution/src/helios_ops/` | the operated assistant |
| `tests/` | unit tests on fakes, and tests on project 5's recorded model answers |
| `load/locustfile.py` | the Locust load test: streams drafts and reports TTFT and total stream time |
| `data/runs/` | project 5's eval runs (routed, small, strong) on its golden set, replayed: the gate's inputs |
| `data/locust/` | stats from two real Locust runs (solution and starter), for the threshold tests |
| `data/recorded_draft_calls.jsonl` | tokens and latencies of project 5's six recorded qwen3:4b summaries |
| `scripts/` | `make_runs.sh` (rebuild `data/runs/`), `load_test.sh` (a real load run with thresholds) |
| `../../testkit/ops_check/` | alerts, load thresholds, eval gate, weekly report (test kit tool) |
| `../../.github/workflows/nightly-regression.yml` | the nightly eval, gate, report and load test |

```
telemetry.py   Telemetry: OpenTelemetry spans and metrics per model call, a JSON log line with the trace id
costs.py       PriceBook, CostLedger (per customer and feature), SpendGuard (budgets: reserve, call, settle)
cache.py       AnswerCache: drafts keyed by (customer, question), LRU + TTL, hit rate and savings
routing.py     the tag prompt and schema, RoutingStats (escalations, savings)
assistant.py   Assistant: tag (small -> strong) and draft (cached, streamed); every model call goes via _call
service.py     FastAPI: /tag, /draft, /draft/stream (SSE + TTFT), /drafts/{id}/feedback, /drafts/{id}/sent
feedback.py    thumbs, edit ratio, production failure -> golden case (masked, deduplicated)
canary.py      sticky per-customer split, and the promote / roll back / wait verdict
release.py     the release gate: a candidate eval run against the pinned baseline
drills.py      the 2 a.m. drill: which alert fires first for each failure
week.py        a simulated production week through the real stack, for the weekly quality report
sim.py         stand-in models built from project 5's recordings, and a slow model for load tests
cli.py         python -m helios_ops serve | week | drills | release
```

## Run it

```bash
export PYTHONPATH=projects/p09-operate/solution/src     # starter/src for your own version
uv run python -m helios_ops drills                       # the 2 a.m. drill table
uv run python -m helios_ops week --out runs/week.md      # the weekly quality report from a simulated week
uv run python -m helios_ops release projects/p09-operate/data/runs/small.json   # blocked: exit 1
uv run python -m helios_ops serve --port 8109            # http://127.0.0.1:8109/docs, stand-in models
curl -N -X POST 127.0.0.1:8109/draft/stream -H 'X-Customer-Id: acc_0001' \
  -H 'content-type: application/json' -d '{"question": "What is my SLA?"}'
projects/p09-operate/scripts/load_test.sh               # 20 users for 15 s, then the thresholds
```

## Test it

```bash
uv run pytest -q projects/p09-operate testkit/ops_check                  # solution: all pass
uv run pytest -q projects/p09-operate testkit/ops_check --tree starter   # the bug-catching tests xfail
P09_LOAD=1 uv run pytest -q projects/p09-operate -k real_load            # a real Locust run (about 20 s)
```

No test calls a model or the network. The real load run binds 127.0.0.1 only and is skipped unless
`P09_LOAD=1`.

## The planted bugs

| Bug | Where | Caught by |
|---|---|---|
| `cache-cross-customer` | `cache.py`: the key is the question alone | `test_p09_cache.py` (two customers, same question; a 600-request proof); the weekly report changes |
| `latency-collapse` | `costs.py`: `SpendGuard.spend` holds its lock across the model call | `test_p09_concurrency.py` (barrier fake: 8 calls must be inside the model at once), the reservation test, the real load run |
| `model-change-drops-accuracy` | `release.py`: the gate looks at the mean alone | `test_p09_release.py`: switching to qwen3:1.7b alone (96.5% -> 93.0%, three tickets broken) must be blocked |

## Concepts in this project

**Three signals.** Metrics say *that* something is wrong, traces say *where*, logs say *what exactly*.
`Telemetry` (`telemetry.py:95`) creates counters and a histogram for calls, errors, latency, tokens and cost,
with model, feature and customer as attributes. Those have few values; a ticket id would create one time
series per request (unbounded cardinality), so ids go in traces and logs only. Nothing records prompt or
answer text: `test_no_customer_text_in_spans` checks it.

**Tracing an LLM call.** One request is one trace: a root span per request (`start_request`,
`telemetry.py:104`) and a child span per model call with OpenTelemetry's GenAI attributes
(`gen_ai.request.model`, `gen_ai.usage.input_tokens`). A streamed response is produced across many
thread-pool hops, so the child span is written when the call ends, with its real start time and an explicit
parent (`trace.set_span_in_context(parent)`, `telemetry.py:152`) instead of a "current span" that would be
attached in one thread and detached in another. The JSON log line (`JsonFormatter`, `telemetry.py:66`) carries
the trace id, so a log search leads to the trace.

**One choke point for model calls.** `Assistant._call` (`assistant.py:96`) reserves budget, calls, books the
real cost and records telemetry; there is no other way to reach a model. `_Metered` (`assistant.py:217`) is a
`ChatClient` decorator that sends each `chat` through `_call`, so llmkit's `complete_json` (which may call
twice) is metered without knowing it.

**Cost per customer and per feature.** `CostLedger.record` (`costs.py:59`) adds to a dict keyed by
`(customer, feature)` and to a per-customer total: O(1) per call and per budget check. The top spenders come
from `heapq.nlargest` (`costs.py:73`): O(n log k) for the top k of n customers. An unknown model raises
(`costs.py:49`): a silent $0 would make the most expensive model look free.

**Spend limits without a global lock.** Check-then-act needs a lock, or two calls both see $9.90 of $10 and
both go ahead. Holding it across the model call serialises the process (the starter's bug). `SpendGuard.spend`
(`costs.py:129`) *reserves* the call's worst case under the lock (`costs.py:133`), runs the call without it,
and *settles* the real cost afterwards. The lock is held for microseconds. `check` (`costs.py:123`) lets the
streaming route refuse with a 429 before the stream starts.

**Routing measured in production.** `Assistant.tag` (`assistant.py:119`) counts escalations and estimates what
the small model saved by pricing its tokens at the strong model's rates (`assistant.py:136`). Nobody knows the
strong model's answer for tickets it never saw, so this is a lower bound (it writes about three times the
tokens): the honest side to err on.

**A cache that cannot leak, by construction.** The key is `(customer, normalised question)`, and `CacheKey`
is that tuple type (`cache.py:28`, `cache.py:72`): no code can look a draft up without saying whose it is.
`OrderedDict` gives O(1) LRU: `move_to_end` on a hit (`cache.py:85`), `popitem(last=False)` past `maxsize`
(`cache.py:97`); entries older than the TTL count as misses. Every hit adds the cost and latency it saved
(`cache.py:87`): that is the "measured in production" part. The proof (lesson 9.25):
`test_no_draft_is_ever_served_to_another_customer` sends 600 requests in a seeded random order and checks every
draft names the customer who asked, while the hit rate stays above 90%.

**Streaming and time to first token.** `POST /draft/stream` (`service.py:92`) sends server-sent events and ends
with `event: done` carrying `ttft_ms` (`service.py:118`). A failure after the headers cannot change the
status, so it travels as `event: error` (`service.py:122`). Checks that can fail (unknown customer, budget) run
before the stream starts (`assistant.py:174`). The handlers are `def`, not `async def`: the model clients
block, and FastAPI runs sync handlers and sync iterators on a thread pool instead of the event loop.

**Load testing TTFT.** Locust times a streaming request to its headers (2 ms in our runs), not to its first
word. The locustfile reads the stream itself and reports "TTFT" and "stream total" through Locust's request
event (`load/locustfile.py:67`); each request asks a unique question (`load/locustfile.py:39`), or the test
measures the cache. `ops_check.loadtest.check` (`loadtest.py:89`) turns thresholds such as `TTFT:p95<=1500`
into a pass or a list of violations, and a threshold on a request name that never ran fails: no data is not a
pass. Measured: solution 147 streams in 15 s, TTFT p95 310 ms; starter 14 streams, TTFT p95 13,965 ms.

**Deterministic concurrency tests.** `BarrierModel` (`tests/p09_fakes.py:64`) lets calls through only when N
are inside the model at once (`threading.Barrier`, `tests/p09_fakes.py:71`). Serialised code never gets two
inside, the barrier times out and the test fails with the peak it saw. No sleeps, no timing thresholds, so it
cannot flake on a slow CI machine.

**Sliding windows for alerts.** `SlidingWindow` (`ops_check/window.py`) keeps events in a `deque`: append on
the right, expire from the left (`window.py:45`), each event in and out once, so amortised O(1), with a running
sum for O(1) mean and count. Percentiles need order: a sorted list with `bisect.insort` (`window.py:37`), O(n)
per insert or removal because of the shift, O(1) per percentile. `AlertEvaluator` shares one window per
(metric, window) between rules (`alerts.py:70`) and needs `min_samples` before a rule may fire
(`alerts.py:84`).

**What we would see first at 2 a.m.** `drills.run_drill` (`drills.py:64`) replays failures through the
default rules: the model server down fires `errors` in 1 minute, GPU contention `slow-answers` in 1, a retry
loop `spend-spike` in 7, a bad release `thumbs-down` in 33 (the eval-score alert waits for the next eval run).
A prompt change that doubles spend fires nothing (it stays under the absolute threshold), and a cache leak
changes no metric at all: some failures only a test can catch.

**Feedback and edits as a quality signal.** `edit_ratio` (`feedback.py:33`) is 1 minus difflib's similarity
over the two word lists, O(n·m) worst case. A thumbs-down or a draft rewritten by more than half becomes a
`ProductionFailure` (`feedback.py:103`); `to_golden_case` (`feedback.py:127`) masks personal data and refuses
if the PII scanner still finds any (`feedback.py:131`); its id is a hash of the content, and `append_cases`
(`feedback.py:138`) keeps a set of known ids, so the same failure reported every day is one case.

**Canary by customer.** `in_canary` (`canary.py:20`) hashes the customer with SHA-256: the same customer is
on the same side on every request and server (Python's `hash()` is salted per process), and raising the
percentage only adds customers. `judge` (`canary.py:72`) waits for enough canary traffic, then rolls back on a
higher error rate, a slower p95 or more thumbs down.

**An eval gate that sees regressions.** `ops_check.gate` (`gate.py:47`) compares a candidate run with a
pinned baseline: the mean may drop by a tolerance, and at most `max_regressions` cases may go from right to
wrong (`gate.py:56`), and every baseline case must be answered (`gate.py:62`). The release policy
(`release.py:21`) allows a 5-point drop, the measured noise on 57 cases, and one regression. Switching to the
small model alone drops 3.5 points, inside the noise, and breaks three tickets: the mean alone misses it.
