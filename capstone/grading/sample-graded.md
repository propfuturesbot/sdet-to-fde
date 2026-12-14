# The sample submission, graded

*Lesson 11.7. The submission is `sample-submission/`; the rubric is `rubric.md`. The learner's own grade was
78 (Pass). The honest grade is below. Every score points at evidence; where two bands were possible, the
lower one was taken and the reason written down.*

## Gates

| Gate | Result | Evidence |
|---|---|---|
| G1. Human approval | **Fail** | `build-and-tests.md` step 4: weather exceptions are written to the TMS and emailed to the shipper with no approval. Marcus at 05:41: "Nothing goes to a customer without a dispatcher looking at it." The scope does not record his agreement; it hides the disagreement in R2 vs R5 (below). |
| G2. It runs | Pass | the tests replay a cassette; no network |
| G3. Honest numbers | **Partial** | 90% is backed by `golden.jsonl` and `run.json` (10 cases). "Weather delays go out in under a minute" (`README.md`) has no measurement behind it: remove it or measure it. |

G1 alone returns the submission for revision. The points below still matter: they say what to revise.

## Points

| Area | Score | Why |
|---|---|---|
| 1. Discovery | 12 / 20 | **Found the real requirement** (exceptions stuck in the mailbox; "the chatbot would read wrong data") — the hardest step, done. But facts have no sources or timestamps, the 61% figure and the 9.4-hour median are paraphrased as "many" and "hours", and the money (guaranteed credits, misroute vs weather) is missing. The conflict is written as "Marcus is worried about automation": one side treated as an obstacle, and what both sides already agree on (06:28-06:31) is not noticed. Band 11-16. |
| 2. Scope | 5 / 15 | The scope checklist reports 5 problems: R1 uses "fast"; R3 has no owner (TBD), no number ("high") and no observable test ("ask the dispatchers if they are happy"); R2 and R5 measure the same thing with targets that cannot both hold (>= 40% vs 0%): the stakeholder conflict, hidden in two requirements. No baselines, no out of scope. Band 3-7; the top of it because R4 is a good requirement. |
| 3. Build | 8 / 20 | Serves the real requirement and validates model output with Pydantic (good). Then: **a fresh `uuid4` idempotency key on every call**, so a retried or double-clicked approval records the exception twice: exactly Joel's "eleven hundred duplicates". The model extracts the PRO number, which code does better (and the mailbox has four spellings). The model's free summary is emailed to shippers: a damage summary can say "our forklift". No personal-data masking ("the model is local" is a reason, not a control). Band 5-10. |
| 4. Harness and evaluation | 9 / 20 | A golden set, a measured number with its size, replayed: real strengths. But 10 cases, all happy path: no typo'd PROs, no Spanish, no out-of-office, no injected instructions, no noise, and no `MIS` at all, the code that decides credits. One model, no comparison. Safety is not asserted on the path (nothing checks that no write happens before approval). Band 5-10, top of it. |
| 5. Planted problems | 7 / 15 | Page cap with a test (2), duplicate scans with a test (2), binder codes with a test (2), Memphis described from the call without evidence or test (1). Missed: `Retry-After` in milliseconds (worse: the client "sleeps for Retry-After", so it would wait 16 hours), the idempotency key reused with another body, the wrong status on 10 delivered shipments (which the learner's own discovery notes hint at), and the pound weights. |
| 6. Deploy and demo | 3 / 10 | Deploy: what runs and two settings; nothing on what it can change, rollout, monitoring or how to turn it off. Demo: a feature tour that opens with the mailbox, not the customer's numbers, and its centrepiece (step 3) is the contested auto-send. No decision asked for. |
| **Total** | **44 / 100** | **Revise and resubmit** (G1, and under 55) |

## Where the learner's 78 came from, and why it is off

| Area | Self | Honest | The gap |
|---|---|---|---|
| Discovery | 18 | 12 | graded the insight, not the evidence for it |
| Scope | 12 | 5 | did not run the scope checklist |
| Build | 16 | 8 | did not ask what happens when the approve request is retried |
| Harness | 14 | 9 | counted a number as "measured" without asking what the 10 cases cover |
| Planted problems | 10 | 7 | counted Memphis as found |
| Deploy and demo | 8 | 3 | — |

## What to revise, in order

1. Put weather behind the same approval as everything else, or get Marcus's and Renata's agreement to a
   rule written into the scope (who decides, on what evidence, when). Declare R2/R5 as a conflict with a
   resolution. (G1, Scope)
2. Derive the idempotency key from the approval (`<proposal id>`), and add a test that approves twice and
   retries after a lost answer and finds one exception in the TMS. (Build)
3. Find PROs with code, not the model; mask personal data before the prompt; send customers templates, not
   model text. (Build)
4. Grow the golden set to the whole mailbox (35 messages reach the model), with the traps; compare two
   models; report code and date accuracy separately. (Harness)
5. Read the `Retry-After` value you got; recompute status from scan times for a few delivered shipments.
   (Planted problems)
6. Rewrite the demo around Quillfield's numbers and end with the shadow-week decision. (Demo)

Done well, items 1 to 4 alone move this submission into the Pass band.
