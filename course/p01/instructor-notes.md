# Project 1 instructor notes

Do not share with students before lesson 1.26.

## The planted problems in `projects/p01-scope/starter/scope/helios-scope.md`

| Bug (`catches` name) | Where | What the checklist says | The fix in the solution |
|---|---|---|---|
| `unmeasurable-requirement` | R1 "make support feel faster and smarter" | measurable FAIL (target "better than today" has no number), testable FAIL ("ask the team"), vague words: better, faster, smarter | Replaced by R1 (median first response <= 4 business hours) and R2 (escalations <= 12%), Maya's own numbers from the call |
| `no-owner` | R4, no ticket text leaves the cloud account, `Owner: TBD` | owned FAIL | Ana Lindqvist owns it; the egress test is hers to accept |
| `hidden-conflict` | R2 (Maya: >= 60% of refund tickets closed without an agent) and R3 (Tom: 0% on the same metric); the "First version" paragraph claims both goals are met | hidden-conflict R2 vs R3 | R3 rewritten as "0% of refund replies sent without agent approval", `Conflicts with: R1`, and a `Resolution:` both owners agreed to (drafts for refunds, never auto-send in v1) |

Three `catches` tests are tagged `unmeasurable-requirement` (measurable, testable/vague, whole checklist),
one `no-owner`, one `hidden-conflict`. On the starter all five are strict xfails.

## Things the checklist cannot see (lesson 1.27)

Use these for the "what did the scope not test" discussion:

- The 9.6-hour baseline comes from a dashboard nobody re-checked. A scope can pass every rule and still
  measure against a wrong number.
- "Business hours" versus clock hours: the same metric name with two definitions passes the checklist.
- The checklist trusts that the named owner agreed. Only the follow-up email makes that visible.
- Refund status questions versus refund decisions: the conflict may be smaller than the draft assumes, and
  only the data (Part 2) can say.
- The weak "Risks" section in the starter ("the model might give wrong answers") passes; no rule reads
  risks. Ask students to write a rule for it, or argue why a person should judge it.

## Discussion prompts

- Maya asks for "faster and smarter" at the very end of the call. What does the FDE do, and why does the
  starter draft still contain it?
- Where in the transcript does the FDE avoid taking sides? Find the sentence.
- Which number in the transcript has no source? (Tom's "about forty" wrong refunds.)
