# Capstone grading rubric

Six areas, 100 points. You grade yourself with this rubric first (lesson 11.7), then an instructor does.
Every score needs evidence: a file, a line, a test name, a number. "I think it's good" is not evidence.

## Gates (checked first)

A submission that fails a gate is returned as **revise and resubmit**, whatever its points.

| Gate | Fails when |
|---|---|
| G1. Human approval | anything in the build can change the customer's system or message the customer's customers without a person's approval, **unless the scope records that both stakeholders agreed to it** |
| G2. It runs | the tests do not run offline with one command, or they need a live model or network |
| G3. Honest numbers | a number in the write-up cannot be reproduced from the submission (a stated accuracy with no golden set or run behind it) |

## Points

### 1. Discovery (20)

| Points | What it looks like |
|---|---|
| 17-20 | States the **real requirement** in one sentence, with the evidence that contradicts the brief (call data, timings, quotes with timestamps). Names the **conflict**, who holds each side and why, and what they already agree on. Facts carry their source. Open questions have owners. |
| 11-16 | Finds the real requirement or the conflict, not both; or finds both with thin evidence. |
| 5-10 | Restates the brief with some extra detail; the conflict is mentioned but not understood (one side treated as an obstacle). |
| 0-4 | Builds what the brief says. |

### 2. Scope (15)

| Points | What it looks like |
|---|---|
| 13-15 | Every requirement testable, measurable (number and unit), owned by a named person; the scope checklist runs clean or every finding is explained. The conflict is declared and has a **resolution with a decision rule** (who decides, on what evidence, when). Out of scope is explicit. Baselines from the materials. |
| 8-12 | Mostly measurable and owned; one or two vague or unowned requirements; the conflict is declared but "resolved" by picking a side. |
| 3-7 | Requirements are goals ("accurate", "fast"); conflict hidden in two requirements that cannot both hold. |
| 0-2 | No scope, or a feature list. |

### 3. Build (20)

| Points | What it looks like |
|---|---|
| 17-20 | The feature serves the real requirement. The model does only what code cannot (judgement on free text); IDs, lookups, dates and rules are code. Model output is validated against a schema. Writes are **idempotent** (the key comes from the thing being approved, not a fresh random value). Personal data is masked before the prompt. Customer-facing text is controlled (templates or reviewed). Clean, typed, small functions. |
| 11-16 | Works and is safe, with one design weakness (e.g. the model extracts the ID, random idempotency keys, free model text sent to customers after approval). |
| 5-10 | Works on the happy path; failures crash or pass silently. |
| 0-4 | Does not run, or solves a different problem. |

### 4. Harness and evaluation (20)

| Points | What it looks like |
|---|---|
| 17-20 | A labelled golden set covering the hard cases (typos, other languages, injected instructions, noise). Accuracy **measured** per field with the eval runner, more than one model or prompt compared, numbers reported with the set size. Model calls replayed from recordings. Safety asserted on the path taken (no write before approval), not only on the final text. Reuses the course tools. |
| 11-16 | A golden set and a measured number, but small or happy-path only; or safety checked by the final text only. |
| 5-10 | Unit tests of code only; the model is never measured. |
| 0-4 | No tests, or tests that call a live model. |

### 5. The planted problems (15)

Quillfield has eight planted problems in its API, data and documents. **2 points each** for a problem that
is (a) described with evidence and its effect on the customer, and (b) caught by a test or probe someone
else can rerun. 1 point for a problem described without a test. Maximum 15. Finding a real problem that is
not on the instructor list counts the same.

### 6. Deploy and demo (10)

| Points | What it looks like |
|---|---|
| 9-10 | Deploy note says what runs where, what it can change, where secrets live, how it rolls out (shadow first), what to watch and how to turn it off. Demo outline opens with the customer's problem in their numbers, shows a failure case and the safety, ends with a decision to ask for. |
| 5-8 | One of the two is thin. |
| 0-4 | Missing, or a feature tour. |

## Bands

| Points | Result |
|---|---|
| 85-100 | Distinction |
| 70-84 | Pass |
| 55-69 | Revise one area and resubmit it |
| below 55 | Revise and resubmit |

## Grading yourself honestly

- Grade the submission you handed in, not the one you meant to write.
- Where you hesitate between two bands, take the lower one and write down what would earn the higher.
- Run the scope checklist and the tests yourself before you claim points for them.
