# Feedback loop

How the services keep getting better after the forward deployed engineer leaves: agents flag bad output,
someone reads the flags every week, and every confirmed failure becomes a test case that runs on every change.
The owner is Helios's support lead; the work is about one hour a week.

## What is collected

| Signal | Where it lands | What it tells you |
|---|---|---|
| Thumbs up or down on every assistant answer, with the question and the answer | `P06_FEEDBACK_FILE` (default `projects/p06-rag/data/feedback.jsonl`) | answers agents did not trust |
| A tag the agent corrects | not built yet: a weekly export from Helios of corrected tags (agreed, owner Helios) | tags the tagging service got wrong |
| A refund proposal rejected | the proposals database (status `rejected`, `decided_by`); a field for the approver's reason is the first item on the backlog | proposals the agent should not have made |
| Blocked tool requests and tool errors per conversation | the refund agent's trajectory log | attempts to talk the agent into something |

Nothing in the list stores more customer data than the system already holds. Proposed, for Helios to
confirm: questions and answers are kept for 90 days, then deleted, unless they became a test case
(rewritten without personal data).

## Weekly review

Thirty minutes, the support lead and one engineer, every week, in this order:

1. Read every thumbs-down and every rejected proposal from the week. For each one decide: system wrong,
   source wrong (a stale article), or the agent's preference.
2. Count changed tags per topic. A topic with more than three changes in a week goes on the agenda.
3. Look at the two trend lines: the share of thumbs-down (the bar for customers is under 5% for two weeks
   running) and the share of rejected proposals (above a few percent means the agent proposes badly).
4. Write down what was decided, in one line per item, in the [status update](../status-update.md).

## Failure to test

Every failure confirmed in the review becomes a test case the same week, before anyone tries to fix it:

1. Rewrite it without personal data and add it to the right file
   ([extending the tests](extending-the-tests/README.md) says which).
2. Run the tests. The new case fails: that proves the case captures the problem.
3. Fix the prompt, the code or the article. The new case passes and no old case breaks.
4. The assistant's known failures run first (`test_p06_known_failures_run_first_and_new_ones_are_recorded`),
   so a regression on something already reported shows up at the top of the run.

The set grows by a few cases a week. After a quarter it holds the failures Helios's own customers produce,
which is worth more than anything we wrote on day one.
