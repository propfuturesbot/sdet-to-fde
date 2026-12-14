# Scope: the Quillfield exception desk (pilot)

*Version 2, agreed with Renata Vale, Marcus Lindqvist, Priya Raman and Joel Ferris. Checked with the scope
checklist (`uv run python -m scope_checklist capstone/reference-solution/scope.md`): no findings.*

## Problem

Six in ten "where is my shipment" calls are about an exception Quillfield already knew about: it was
emailed to exceptions@ and not yet recorded in the TMS or passed on (median 9.4 hours). Customers find out
from their own warehouse and call. A customer chatbot reading the TMS would repeat the same wrong answer.

## What we build

An **exception desk** for the dispatcher. Every email to exceptions@ is read: code finds the PRO number and
checks it against the TMS, a local model reads what happened (exception code, new delivery date, a one-line
summary). The desk shows Denise a ready proposal: shipment, code, date, warnings, the customer notice. One
click approves: the exception is written to the TMS (once, however often she clicks) and the notice goes to
customer service's queue. Nothing is written or sent without that click.

## Out of scope (this pilot)

- A customer-facing chatbot. It is phase 2, once exceptions are in the TMS within two hours; it would
  answer from the same data.
- Sending anything to customers automatically (see R5).
- Fixing the TMS's own problems (tms-issues.md): reported to Joel with probes he can rerun; the desk works
  around them.

## Requirements

- R1: Every exception email is approval-ready within 15 minutes
  - Owner: Marcus Lindqvist
  - Metric: time from email received to proposal ready, minutes, 95th percentile
  - Baseline: no proposals today (email to TMS by hand: median 9.4 hours)
  - Target: <= 15 minutes
  - How we test: log both timestamps for every email in the pilot and compute the 95th percentile weekly
- R2: Exceptions reach the TMS within two business hours
  - Owner: Marcus Lindqvist
  - Metric: email received to exception recorded in the TMS, business hours, median
  - Baseline: 9.4 hours
  - Target: <= 2 hours
  - How we test: compare the email timestamp with the TMS event time for every approved proposal, weekly report
- R3: The drafted exception code is right
  - Owner: Priya Raman
  - Metric: share of proposals approved without changing the code, %
  - Target: >= 90%
  - How we test: run the eval runner on the 35-case golden set on every change (measured: see README); in the pilot, count approvals with and without a code change
- R4: No exception is recorded twice and none is lost
  - Owner: Joel Ferris
  - Metric: duplicate or missing exceptions per week, count
  - Target: 0 duplicates, 0 lost
  - How we test: tests replay double approvals and retried requests; weekly query of TMS exception events against approved proposals
- R5: Nothing changes in the TMS or reaches a customer without a dispatcher's approval
  - Owner: Marcus Lindqvist
  - Metric: TMS writes or customer notices without an approval record, per week
  - Target: 0 per week
  - How we test: trajectory assertions in the test suite; weekly audit log query
  - Conflicts with: R6
  - Resolution: approval stays on for every code in the pilot. After 4 weeks, any code whose drafts were right at least 98% of the time may skip approval if Marcus and Renata both sign off
- R6: Customers hear about an exception before they call
  - Owner: Renata Vale
  - Metric: share of "where is my shipment" calls about an exception the customer had not been told about, %
  - Baseline: 61%
  - Target: <= 30%
  - How we test: Priya's team repeats the 200-call sample in month 2 of the pilot and compares
  - Conflicts with: R5
- R7: No personal data leaves Quillfield's network for the model
  - Owner: Joel Ferris
  - Metric: personal data found in prompts and logs, per week
  - Target: 0 per week
  - How we test: the eval runner's personal-data scanner runs on every prompt in the test suite and on a daily sample of logs

## Risks

| Risk | Mitigation |
|---|---|
| A wrong code on a guaranteed shipment decides a credit | proposals on guaranteed shipments where the cause is ours are flagged; the dispatcher sees the email next to the draft |
| An email tells the model what to do | the email is data in the prompt; the model can only fill one form; flagged on screen; no tools |
| The TMS status is wrong (late scans, Memphis clock) | the desk reads the cleaned timeline, not `status`; reported to Joel |
| Denise is away | any dispatcher can approve; proposals wait in the queue, they do not expire |
