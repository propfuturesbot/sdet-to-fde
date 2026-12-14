# Monitoring summary: Helios ticket assistant

**For:** whoever is on call, and Helios's support lead
**What it covers:** what is measured, which alerts exist and why, what each one would catch, and what no
alert can catch.

## What is measured

| Signal | Where | Attributes | Used for |
|---|---|---|---|
| `llm.calls`, `llm.errors` (counters) | every model call | model, feature, customer | error rate |
| `llm.latency` (histogram, ms) | every model call | model, feature, customer | p50/p95 per feature |
| `llm.tokens` (counter) | every model call | + direction (input/output) | cost checks, token bloat |
| `llm.cost` (counter, USD) | every model call | model, feature, customer | spend per account and feature |
| `cache.lookups` (counter) | every draft request | feature, hit | hit rate |
| traces | one per request, one span per model call | GenAI attributes, cost, escalated, cache hit | where the time went |
| JSON logs | one line per model call | trace id, tokens, cost, latency | the detail behind a trace |
| feedback | thumbs, edit ratio of each sent draft | draft id | quality between eval runs |
| nightly eval | 57 golden tickets, replayed | - | quality against the pinned baseline |

Ticket ids and user ids never appear as metric attributes (one time series per request would make the metrics
store unusable); prompt and draft text never appears anywhere in telemetry.

## Alerts

| Alert | Rule | Severity | Catches | Measured in the drill |
|---|---|---|---|---|
| `errors` | mean error > 5% over 5 min, at least 20 calls | page | model server down, auth broken, bad deploy | 1 min after the server stopped |
| `slow-answers` | p95 latency > 8 s over 5 min, at least 20 calls | page | GPU contention, a slower model | 1 min after latency went x5 |
| `spend-spike` | spend > $5 in an hour | page | retry loops, abuse, a runaway agent | 7 min after a client started retrying |
| `thumbs-down` | > 25% of 30+ ratings in an hour | ticket | a release that writes worse drafts | 33 min after the bad release |
| `quality-drop` | nightly eval mean < 93% over a day | ticket | a model or prompt change that got through | at the next eval run |

Every rule needs a minimum number of samples: at 3 a.m. one failure in two calls is noise, not an incident.
The thresholds are starting points; an alert that fires and is ignored is worse than none.

## What no alert here catches

- **A cache serving one account's draft to another.** Nothing changes in any metric: it is a plausible answer
  to the wrong person. Covered by a test that proves the cache key includes the account
  (`test_no_draft_is_ever_served_to_another_customer`), which runs on every build.
- **Spend that doubles but stays under $5 an hour** (for example a prompt change that doubles output tokens).
  Proposed: a relative rule, spend more than 50% above the same hour last week.
- **Slow drafts at low traffic.** The draft latency rule needs 20 samples in 5 minutes; overnight traffic
  never reaches that. In the simulated week a looser rule (5 samples in an hour) fired on day 1, because the
  recorded drafts take 43-76 s (thinking on, shared GPU): the drafting setup needs fixing before launch, not
  a quieter alert.

## Before each release

1. The eval gate against the pinned baseline: at most a 5-point drop and at most one ticket going from right
   to wrong.
2. The load test: time to first word p95 at most 1.5 s, whole draft p95 at most 3 s, at most 1% failures.
3. A canary to 5% of accounts (chosen by a stable hash of the account id), compared with the rest: roll back
   on +1 point of errors, a 25% slower p95 or +5 points of thumbs down.
