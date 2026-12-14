# Release note: Helios ticket assistant, release 2 ("operated")

**For:** Helios Support's support lead and on-call engineer
**Status:** ready to ship as a canary to 5% of accounts, then 25%, then everyone

## What changed

- **Drafts stream.** `POST /draft/stream` sends the reply draft as it is written and ends with its draft id
  and timings, so an agent sees the first words in about 0.3 s with the stand-in model instead of waiting
  for the whole draft.
- **Every model call is measured.** One trace per request, metrics for calls, errors, latency, tokens and cost
  by model, feature and account, and one JSON log line per call with the trace id. No ticket text or draft
  text is recorded anywhere in telemetry.
- **Spend limits per account.** Each account has a budget for the billing period. A call that would not fit is
  refused before it is made (HTTP 429); calls already running are reserved against the budget, so concurrent
  calls cannot overspend it together.
- **Drafts are cached per account.** The same question from the same account within 24 hours is answered from
  memory. A cached draft is never served to another account.
- **Feedback.** Agents can rate a draft (thumbs up or down), and the reply they actually send is compared with
  the draft. Corrected tags become golden-set cases automatically; rejected drafts are queued for review.

## What did not ship, and why

Tagging with qwen3:1.7b alone (no escalation to qwen3:4b) was proposed to cut tagging cost. The release gate
blocked it: on the 57-ticket golden set accuracy goes from 96.5% to 93.0%, and three tickets that were tagged
correctly are now wrong (a partial refund tagged billing, a webhook problem tagged bug, an invoice refund
tagged billing). Tagging keeps the routed setup.

## What was tested

- 67 automated tests on the service, the cost guard, the cache, feedback, the canary and the alert rules,
  no model or network needed; the model answers come from recordings of the real models.
- The cache was tested with 600 requests from five accounts asking overlapping questions in random order: every
  draft named the account that asked.
- Eight model calls at once run as eight calls at once (the previous build ran them one at a time).
- Load: 20 agents streaming drafts for 15 s: 147 drafts, time to first word p95 310 ms, whole draft p95 1.1 s,
  no failures. The build fails if the first word takes over 1.5 s at p95.
- The eval gate passes: routed tagging 96.5%, unchanged.

## What to watch after release

| Signal | Normal | Act when |
|---|---|---|
| model errors | under 1% | over 5% of 20+ calls in 5 minutes (pages) |
| draft p95 latency | see the weekly report | over 8 s in 5 minutes (pages) |
| spend | about $0.10 an hour (simulated week: $13.15) | over $5 in an hour (pages) |
| thumbs down | about 5% of ratings | over 25% of 30+ ratings in an hour |
| nightly eval | 96.5% | under 93% |
| canary vs the rest | equal | higher error rate (+1 point), p95 25% slower, or +5 points of thumbs down: roll back |

Rollback: set the canary percentage to 0; the previous release keeps serving every account. No data migration.
