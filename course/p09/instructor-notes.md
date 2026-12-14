# Project 9 instructor notes: "Run it for all our customers, tell us what it costs, wake someone first"

The starter (`projects/p09-operate/starter/src/helios_ops/`) is the solution with three planted bugs in three
files (`cache.py`, `costs.py`, `release.py`); `diff -r solution/src starter/src` shows only those lines. The
starter runs, serves, streams and passes every test that does not look for the bugs.

## The planted bugs

| Bug (marker) | Where | What the starter does | The fix |
|---|---|---|---|
| `cache-cross-customer` | `cache.py`, `AnswerCache.key` | keys drafts on the normalised question alone ("many customers ask the same questions") | key on `(customer, question)`, and make the key's *type* a tuple so no lookup can omit the customer |
| `latency-collapse` | `costs.py`, `SpendGuard.spend` | holds one lock around budget check, model call and booking ("so two calls can never both pass the check") | reserve the worst case under the lock, call without it, settle under the lock |
| `model-change-drops-accuracy` | `release.py`, `RELEASE_GATE` | gates on the mean alone, with the tolerance set to the measured noise (5 points) | also allow at most one case to go from right to wrong |

All three are "reasonable" decisions with a reason written next to them. That is the point: none of them is a
typo, and each one passes a demo.

## Which tests catch which bug

| Bug | Tests (`projects/p09-operate/tests/`) | How |
|---|---|---|
| `cache-cross-customer` | `test_p09_cache.py`: `test_another_customer_asking_the_same_question_gets_their_own_draft`, `test_no_draft_is_ever_served_to_another_customer`; `test_p09_week.py`: `test_the_committed_weekly_report_is_generated_from_this_code` | the fake drafter writes the account id into every draft, so a draft served to the wrong customer is visible in the text. The week's cache "hits" go up on the starter and the committed report no longer matches |
| `latency-collapse` | `test_p09_concurrency.py` (3 tests), `test_p09_costs.py`: `test_reservations_stop_two_concurrent_calls_from_both_passing_the_check`; `test_p09_load.py`: `test_a_real_load_run_meets_the_thresholds` (P09_LOAD=1) | `BarrierModel` lets calls through only when 8 are inside the model at once. The starter never has more than one inside, the barrier times out after 2 s, and the test fails with "only 1 call(s) ever ran at once". No sleeps, no timing thresholds: it cannot flake |
| `model-change-drops-accuracy` | `test_p09_release.py`: `test_switching_to_the_small_model_alone_is_blocked` | project 5's recorded runs: routed 96.5% (baseline) vs qwen3:1.7b alone 93.0%. 3.5 points is inside the tolerance; three tickets flip right -> wrong (t10008, t11777, t90002) and one flips back (t10568) |

Each bug was also applied alone to a copy of the solution: each one is caught by its own tests and no
others (cache: 3 xfail; costs: 4; release: 1).

Results: solution 50 passed and 1 skipped (the real load run) in under a second; starter 42 passed, 8
xfailed, 1 skipped in about 9 s (four barrier time-outs of 2 s); `testkit/ops_check` 17 passed. The real
load run takes about 20 s.

## What the load test measured (real Locust runs, `data/locust/`)

20 users, 15 s, a stand-in model with a 0.3 s time to first token and 30 words at 20 ms each, on a laptop:

| Tree | Streams completed | TTFT p50 / p95 | Stream total p95 | `POST /draft/stream` p95 (headers only) |
|---|---|---|---|---|
| solution | 147 | 310 / 310 ms | 1,100 ms | 6 ms |
| starter | 14 | 7,700 / 13,965 ms | 14,743 ms | 7,400 ms |

Two things to point at: Locust's own row for the request measures the headers, not the answer (6 ms on the
solution), which is why the locustfile reports TTFT itself; and the starter's *header* time grows too,
because the advisory budget check before the stream waits on the same lock.

## Lesson 9.24: what we would see first at 2 a.m.

`python -m helios_ops drills` replays six failures through `ops_check.DEFAULT_RULES` (a request every 6 s,
fault after one hour, the alerting system evaluating once a minute):

| Failure | First alert | Minutes after it started |
|---|---|---|
| the model server stops answering | `errors` (mean error > 5% over 5 min, 20 samples) | 1 |
| a batch job shares the GPU (latency x5) | `slow-answers` (p95 > 8 s over 5 min) | 1 |
| a client retries in a loop (11x calls) | `spend-spike` (> $5 in an hour) | 7 |
| a release makes drafts worse | `thumbs-down` (> 25% of 30+ ratings in an hour) | 33 |
| a prompt change doubles output tokens | nothing fires | - |
| the cache serves one customer's draft to another | nothing fires | - |

Discussion: the eval-score alert would also catch the bad release, but only at the next eval run (up to six
hours here): online feedback beats the offline eval on speed, the eval beats feedback on certainty. The
doubled spend stays under an absolute threshold; ask the class for a relative rule (same hour last week, +50%).
The leak changes no metric at all: the only defence is the test in lesson 9.25.

## Lesson 9.25: can a cache leak data?

Make the class argue it before showing the code. The answer has three layers:

1. **By construction**: the key type is `tuple[str, str]` = (customer, question), and `get` takes the
   customer. Code that forgets the customer does not type-check.
2. **By test**: `test_no_draft_is_ever_served_to_another_customer` sends 600 requests in a seeded random order
   from five customers asking overlapping questions in different spellings; every draft must name the customer
   who asked, and the hit rate must stay above 90% (so the test cannot pass by disabling the cache).
3. **By what it does not cover**: a cache keyed correctly can still leak if the *value* holds another
   customer's data (a draft that quotes a shared help-centre article is fine; one built from another
   account's tickets is not), and the semantic cache of project 5 is per account for the same reason. Ask
   where else a cache hides in this stack (the HTTP layer, a CDN, the model provider's prompt cache).

## The simulated week (lesson 9.27)

`course/p09/weekly-quality-report.md` is generated by `python -m helios_ops week`, and a test fails if the
committed file and the code disagree. Be explicit with students about what is real: the stack, the routing
decisions, the tokens and latencies (project 5's recordings) are; the traffic mix and the agents' feedback are
seeded simulations. The latencies are high (tags p95 60 s, drafts 76 s) because the recordings were made with
Qwen3's thinking on while other jobs shared the GPU: a real finding to put in the report, not to hide.

## The other lessons, and where they live

| Lesson | Code | Tests |
|---|---|---|
| 9.1-9.3 logs, metrics, traces | `telemetry.py` | `test_p09_telemetry.py` |
| 9.4-9.5 cost per customer, budgets | `costs.py`, `Assistant._call` | `test_p09_costs.py` |
| 9.6-9.7 routing and caching measured | `RoutingStats`, `CacheStats` | `test_routing_counts_...`, `test_the_same_question_is_answered_once_...` |
| 9.9-9.10 load test, thresholds | `load/locustfile.py`, `ops_check/loadtest.py`, `scripts/load_test.sh` | `test_p09_load.py`, `test_ops_check_loadtest.py` |
| 9.12-9.13 eval gate, nightly | `ops_check/gate.py`, `release.py`, `.github/workflows/nightly-regression.yml` | `test_p09_release.py`, `test_ops_check_gate.py` |
| 9.15 canary | `canary.py` | `test_p09_canary.py` |
| 9.16-9.18 feedback, edits, failures to golden cases | `feedback.py`, `service.py` feedback routes | `test_p09_feedback.py`, `test_p09_service.py` |
| 9.19-9.20 alerts | `ops_check/window.py`, `ops_check/alerts.py` | `test_ops_check_window.py`, `test_ops_check_alerts.py` |
| 9.21 the model version changes | `python -m helios_ops release RUN` | `test_the_strong_model_alone_passes` |
| 9.22-9.23 incidents | `course/p09/incident-report.md` | - |
| 9.26-9.27 deliverables | `release-note.md`, `monitoring-summary.md`, `weekly-quality-report.md` | `test_p09_week.py` |
