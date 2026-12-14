# Part 12: instructor notes (getting hired)

Part 12 has two halves. The career material is in `course/p12/`. The three practice tasks are real, tested
code in `projects/p12-interview/`. The starter for each task runs on the happy path and breaks where an
interviewer will push. `diff -r solution/src starter/src` shows only the planted lines.

## Lessons and where they live

| Lesson | Material |
|---|---|
| 12.1 Reading a posting | `reading-a-posting.md`: three fictional postings (builder, sales, mixed), the verb test |
| 12.2 What to check before applying | `before-you-apply.md` |
| 12.3-12.4 Résumé | `resume-rewrite.md`: the pattern, a fictional QA résumé before and after, a line-by-line table |
| 12.5-12.6 Portfolio, test kit as proof | `portfolio.md`: the README layout, the case-study paragraph, project and testkit maps |
| 12.7 The loop | `interview-loop.md`, "The rounds" |
| 12.8 Recruiter screen | `interview-loop.md`: the two-minute template and an example |
| 12.9 Integration task | `interview-loop.md`, plus `projects/p12-interview/tasks/task1-integration/` |
| 12.10 Timed SQL | `interview-loop.md`, plus `projects/p12-interview/tasks/task2-sql/` |
| 12.11 System design under constraints | `system-design-under-constraints.md`: the method and an air-gapped worked example |
| 12.12-12.13 Case decomposition | `interview-loop.md`: the five steps and the furniture-retailer think-aloud |
| 12.14 Behavioural | `behavioural-stories.md`: STAR with weights, three stories (customers, conflict, evidence) |
| 12.15 Practice task 1 | `projects/p12-interview/tasks/task1-integration/` (PROMPT, WORKED_ANSWER), `tests/test_p12_sync.py` |
| 12.16 Practice task 2 | `projects/p12-interview/tasks/task2-sql/`, `data/support.sql`, `data/contacts.csv`, `tests/test_p12_data.py` |
| 12.17 Practice task 3 | `projects/p12-interview/tasks/task3-design/` (PROMPT, DESIGN, WORKED_ANSWER), `tests/test_p12_design.py` |
| 12.18-12.19 First engagement, 30 days | `first-engagement-and-30-days.md` |

## The planted bugs

| Bug (marker) | Where | What the starter does | The fix |
|---|---|---|---|
| `updates-ignored` | `task1_sync/store.py`, `UPSERT` | `INSERT OR IGNORE` | `ON CONFLICT (id) DO UPDATE ... WHERE excluded.updated_at > records.updated_at` |
| `no-resume` | `task1_sync/sync.py`, `sync` | `cursor = None` | `cursor = store.cursor()` |
| `rate-limit-ignored` | `task1_sync/sync.py`, `_fetch` | no `except RateLimited` | wait `retry_after`, not counted as a failure |
| `ties-dropped` | `task2_data/queries.py`, Q1 | `ROW_NUMBER() ... ORDER BY tickets DESC, account_id` | `RANK() ... ORDER BY tickets DESC` |
| `unanswered-dropped` | `task2_data/queries.py`, Q2 | `JOIN first_reply` | `LEFT JOIN first_reply` (the `COALESCE` is already there) |
| `bridge-not-merged` | `task2_data/dedupe.py`, `group_duplicates` | greedy "first matching group" | union-find |
| `non-compliant-fallback` | `task3_design/constraints.py`, `choose_endpoint` | a second loop returns any healthy endpoint | delete the loop; raise `NoCompliantEndpoint` |
| `budget-checked-after` | `task3_design/budget.py`, `try_spend` | `spent += cost; return spent <= limit` | check, then spend |
| `pii-in-logs` | `task3_design/assistant.py`, `draft` | logs `email` raw | `redact(email)` |

Results: solution 33 passed; starter 19 passed, 14 xfailed. Each run takes well under a second, with no
network and no model.

Two of these bugs pass a naive check, and they make good discussion questions:

- `updates-ignored` passes "run twice and nothing changes". Ask the class why that test is not enough.
- `ties-dropped` produces tidy, plausible output, and the tie-break on `account_id` makes it deterministic.
  Ask: "How would you have noticed?" (Answer: count one region by hand.)

## How to run the practice tasks in class

- **Timed, alone, then compared.** Students do a task against the timer in the starter, then read the
  worked answer and list three differences. These are usually in the questions they asked and the order of
  work, more than in the code.
- **Pairs as interviewer and candidate.** The interviewer has the worked answer and the "What the
  interviewer looks at" list in each `PROMPT.md`. They answer clarifying questions with the facts in the
  worked answer (for task 1: `id` is the key, `updated_at` never goes backwards, no deletes, about two
  million records).
- **Task 3 is a talk, not a build.** Give 45 minutes with a whiteboard. Show the skeleton and the tests
  afterwards, as "this is how you would prove the constraints in a real engagement".

## A rubric for the practice tasks

Score each line 0 (absent), 1 (partly) or 2 (clear). A strong candidate scores 8 or more out of 12.

| | Task 1 | Task 2 | Task 3 |
|---|---|---|---|
| Asked before building | identity, ordering, deletes, volume | ties, no-reply tickets, boundary | hard vs soft constraints, who reads logs, safe failure |
| Tests before code | idempotency, resume, 429 | a number checked by hand | a test per constraint |
| The core decision, said out loud | one transaction for page and checkpoint | `RANK` and `LEFT JOIN`, and why | no non-compliant fallback |
| Failure handling | 429 vs 503, giving up | NULL handling | every failure is a hand-off |
| Complexity and cost | requests per run; O(p) per page | O(t) scans; union-find O(n alpha(n)) | the monthly cost arithmetic and the guard |
| What is not done | deletes, 429 cap, schema checks | possible duplicates by name for review | open questions for the customer |

## Common student mistakes

- **Task 1:** saving the checkpoint in a separate transaction "after" the page, and testing only the happy
  path. Or catching `Exception` and retrying everything, including bugs.
- **Task 2:** `DENSE_RANK` because "it handles ties". It does, but for the top three it adds Dune Cycles
  (see the worked answer). And `julianday` arithmetic that flips ticket 8 at exactly 60 minutes.
- **Task 3:** naming a model in the first minute, and "fall back to the public API during an outage" as
  resilience. Treat the second as a failing answer in this round, and explain why.

## The career material: notes for discussion

- **Postings.** Everything in the postings is fictional, including Ferrowind, Calderpoint and Lumenvale.
  Have students bring two real postings and sort them with the verb test. Disagreements about the mixed
  ones are useful. They practise the recruiter questions.
- **Résumé.** The rule that matters most is honest numbers. Ask each student how they would answer "how did
  you measure that?" for every number on their résumé.
- **Portfolio.** Insist that students describe their own work exactly: the fixes, tests and write-ups. Not
  Helios, not the solution trees.
- **Behavioural.** The three example stories are fictional, and students must not reuse them. They are there
  to show proportion: half the time on action, a number in the result, and a reflection.
- **First engagement.** Students without a current job can do the same with a non-profit, a friend's small
  business, or an open-source project's maintainers as the customer.

## Names

All names in Part 12 are fictional: the candidate Jordan Ellis; the companies Harrowgate Payments, Bellcote
Logistics, Ferrowind, Calderpoint, Lumenvale and Aldenmoor Mutual; and the accounts and contacts in the task
2 fixtures. The prices in the task 3 design and in the air-gapped example are illustrative.
