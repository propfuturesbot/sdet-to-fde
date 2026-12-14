# Incident report: drafts took 14 seconds to start after the spend-limit release

*A worked example for lessons 9.22-9.23. The scenario is the starter's `latency-collapse` bug shipped to
production; the numbers are from the real load runs in `projects/p09-operate/data/locust/`. Times are
illustrative.*

**Status:** resolved. **Severity:** 2 (degraded for every account, no data lost or exposed).
**Duration:** 41 minutes, 14:05 to 14:46 UTC.

## What happened

Release 2.0 added spend limits per account. From 14:05, drafts took 8 to 14 seconds to show their first
words instead of about 0.3 s, and under the afternoon peak agents saw drafts time out. Tagging was
unaffected.

## Impact

- Every account using drafts during the window. Time to first word p95 went from 310 ms to 13,965 ms;
  completed drafts per 15 s of load fell from 147 to 14.
- Agents wrote replies by hand during the window. No wrong data was shown, no spend limit was exceeded.

## Timeline (UTC)

| Time | Event |
|---|---|
| 14:00 | release 2.0 deployed to all accounts at once (the canary step was skipped: "it only adds a budget check") |
| 14:05 | `slow-answers` pages: draft p95 latency over 8 s |
| 14:12 | on call sees model latency normal in the traces (`chat qwen3:4b` spans about 1 s) but request spans of 8-14 s: the time is spent before the model call |
| 14:20 | thread dump: request threads waiting on `SpendGuard._lock`; one thread holds it while streaming |
| 14:24 | rolled back to 1.9; time to first word back to normal by 14:26 |
| 14:46 | fix (reserve-call-settle) deployed as a canary to 5%, then to everyone after the canary check passed |

## Cause

`SpendGuard.spend` held one lock around the budget check, the model call and the booking of its cost, to stop
two concurrent calls from both passing the check. A streamed draft holds the model call for its whole
length, so every other request in the process, for every account, waited for it. Requests were served one at
a time. The tests passed because every test made one request at a time.

## What went well, what did not

- Went well: the latency alert fired within minutes; the trace showed at once that the model was not slow.
- Did not: the release skipped the canary, and no test or load test ran concurrent requests.

## Follow-ups

| Action | Owner | Status |
|---|---|---|
| Reserve the worst-case cost under the lock, call without it, settle after (`costs.py`) | assistant team | done |
| Concurrency tests with a barrier fake: 8 calls must be inside the model at once | assistant team | done |
| Load test in the nightly run with a time-to-first-word threshold that fails the build | assistant team | done |
| Every release goes through the canary, including "small" ones | release owner | done |
| Alert on request-span time minus model time (time waiting inside our own code) | on call | open |
