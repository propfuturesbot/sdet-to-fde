# Part 11: instructor notes (the capstone)

The capstone is a second customer, Quillfield Freight (an LTL carrier), in `capstone/quillfield/`. Learners
get the brief, four documents, a mailbox export, API access and a kick-off transcript, and run a whole
engagement without steps. They grade themselves with `capstone/grading/rubric.md`; you grade with the same
rubric. The reference engagement (`capstone/reference-solution/`) is shown after submission, in lessons
11.9-11.12.

Keep `capstone/quillfield/PLANTED.md` and `capstone/reference-solution/` away from learners until they
submit (if they work in a fork of the full repository, ask them not to open either; the honour system is
part of lesson 11.5).

## What learners should discover

| | Where it is hidden | What a strong learner writes |
|---|---|---|
| The real requirement | the brief asks for a chatbot; the call centre report says 61% of tracking calls are exceptions already in the mailbox, median 9.4 h to the TMS; Priya at 05:20 | "Exceptions emailed to exceptions@ are in the TMS and the shipper is told within two hours" (or similar, with a number) |
| The conflict | Renata (auto-notify customers now) vs Marcus (nothing goes out or changes without a dispatcher), 05:30-06:31 | both sides with their reasons, what they agree on ("customer hears first, from us, checked"), a decision rule rather than a winner |
| The money | Priya 06:10; service guide "within our control" | a wrong code on a guaranteed shipment (misroute vs weather) decides a credit |
| Joel's constraint | 07:26, "eleven hundred duplicate exceptions" | idempotent writes, announced |

## The planted problems

Eight, listed with numbers and hints in `capstone/quillfield/PLANTED.md`: four API bugs (`page_cap`,
`retry_after_ms`, `idempotency_ignores_body`, `status_by_event_id`), three data problems
(`terminal_local_time`, `duplicate_events`, `weight_in_pounds`) and one document problem (`binder_codes`),
plus nine mailbox traps. Each system problem is a switch: `QUILLFIELD_FIXED=all` serves the fixed system,
`QUILLFIELD_FIXED=page_cap` fixes one, for live demos of "before and after".

Typical results from pilot cohorts are not available yet; expect most learners to find the page cap, the
duplicates and the binder codes (they are on the path of any build), about half to find Memphis (it needs
a per-terminal median) and the status problem, and few to test idempotency with a *different* body or read
the `Retry-After` value they got.

## Grading

- Check the gates first (G1 human approval, G2 runs offline, G3 numbers reproducible).
- Run `uv run python -m scope_checklist submission/scope.md` and `uv run pytest -q submission` yourself.
- Use `capstone/grading/sample-graded.md` as the model for the grade sheet: a score per area, each with
  evidence, the gap between the learner's self-grade and yours, and the revisions in order.
- The commonest G1 failure is the sample's: auto-sending "low-risk" codes because the sponsor wanted it.
  The fix is not "always approve"; it is getting both stakeholders to agree a rule, in the scope.
- Credit real problems not on the list (2 points each, same standard).

## Lessons and where they live

| Lesson | Material |
|---|---|
| 11.1 The capstone brief | `brief-for-learners.md`, `capstone/quillfield/materials/brief.md` |
| 11.2 Working from written materials | the call centre report, service guide, exception codes, mailbox export |
| 11.3 The recorded stakeholder interview | `capstone/quillfield/materials/interview-transcript.md` |
| 11.4 Planning your engagement | the scope checklist (`testkit/scope_checklist`), Part 1 |
| 11.5 What "without step-by-step help" means | the 30-minute rule; earlier projects as recipes |
| 11.6 The grading rubric | `capstone/grading/rubric.md` |
| 11.7 Grading yourself honestly | `capstone/grading/sample-submission/`, `sample-graded.md` |
| 11.8 Submitting your capstone | `submission.md` |
| 11.9-11.12 The reference solution | `walkthrough.md`, `capstone/reference-solution/` |

## Tests

`uv run pytest -q capstone`: Quillfield's own tests (the API as documented, the seed, the mailbox export)
and the reference solution's harness. All offline: Quillfield runs in-process on a fake clock and the model
is replayed from `capstone/reference-solution/data/cassettes/`. Re-record with
`capstone/reference-solution/scripts/record.sh` (local Ollama, qwen3:1.7b and qwen3:4b).

## Discussion prompts

- Renata asked for a chatbot and gets a dispatcher tool. How do you tell a sponsor that, and keep her as
  the sponsor? (Her demo, her metric R6, phase 2 stays on the table.)
- The sample submission's weather auto-send is a reasonable idea. What makes it a gate failure? (It was
  decided by the engineer, not agreed by the two people who own the risk.)
- Which of the eight problems would you report first, and to whom? (Status: customers see it daily.)
- The desk detects the Memphis clock from the data instead of hard-coding "MEM". What happens to each
  approach the day Quillfield replaces the scanners?
