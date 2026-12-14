# Project 12: three practice interview tasks

Part 12, "Getting hired". An FDE interview loop usually has three technical rounds: a timed build against an
API, a data and SQL round, and a system design round with a customer's constraints. This project has one
practice task for each. Each task has the prompt the candidate gets, the starter they begin from, a finished
solution with tests, and a worked answer that thinks aloud, names the trade-offs and gives the Big-O.

The career material for Part 12 (postings, résumé, portfolio, the loop, behavioural stories, the first 30
days) is in `course/p12/`.

## What is here

| Path | What it is |
|---|---|
| `tasks/task1-integration/` | `PROMPT.md` and `WORKED_ANSWER.md`: sync a paginated, rate-limited API into SQLite, idempotently (60 min) |
| `tasks/task2-sql/` | `PROMPT.md` and `WORKED_ANSWER.md`: two timed SQL problems and a deduplication task (60 min) |
| `tasks/task3-design/` | `PROMPT.md`, `DESIGN.md` (the design doc) and `WORKED_ANSWER.md`: an AI assistant under no-public-API, EU-residency and budget rules (45 min) |
| `data/support.sql` | the task 2 helpdesk: 8 accounts, 15 tickets and their events, each wait commented |
| `data/contacts.csv` | the task 2 CRM export with duplicates, including one that bridges two others |
| `starter/src/interview/` | where you start: each task runs on the happy path and breaks where the interviewer will push |
| `solution/src/interview/` | the worked answers as code |
| `tests/` | `test_p12_sync.py`, `test_p12_data.py`, `test_p12_design.py` |

```text
interview/
  task1_sync/    api.py (the vendor's API, given), store.py (SQLite + checkpoint), sync.py (the loop)
  task2_data/    queries.py (Q1, Q2), dedupe.py (union-find over emails and phones)
  task3_design/  constraints.py, budget.py, redact.py, assistant.py, proposal.py (the design's numbers)
```

## How to practise

1. Read a task's `PROMPT.md`. Set a timer.
2. Work in `starter/src/interview/`. Talk out loud, or record yourself: the think-aloud is half the grade.
3. Run the tests against your starter:

   ```bash
   uv run pytest -q projects/p12-interview --tree starter   # the catches tests fail (x) until you fix them
   uv run pytest -q projects/p12-interview                  # the solution: everything passes
   ```

4. When the timer ends, write down what you would do next, then read `WORKED_ANSWER.md`. Compare your
   questions, the order you did things in, and what you left out, as well as the code.

When you fix a bug in the starter, its `catches` test starts passing, and pytest reports it as
`XPASS(strict)`. That is the signal that it is fixed.

## The planted problems

| Bug (marker) | Task | What the starter does | Test |
|---|---|---|---|
| `updates-ignored` | 1 | `INSERT OR IGNORE`: a second run "changes nothing" because it cannot change anything | `test_p12_sync_picks_up_a_changed_record` |
| `no-resume` | 1 | always starts at `cursor = None`: rereads everything, and after a crash starts over | `..._second_run_reads_only_what_changed`, `..._resumes_after_a_crash_without_rereading` |
| `rate-limit-ignored` | 1 | a 429 is not caught, so the sync dies on the first rate limit | `..._waits_out_a_429_for_exactly_retry_after` |
| `ties-dropped` | 2 | `ROW_NUMBER` instead of `RANK`: Cedar Books, tied second in the EU, vanishes | `test_p12_sql_top_accounts_keep_ties` |
| `unanswered-dropped` | 2 | `JOIN` instead of `LEFT JOIN`: tickets nobody answered leave the SLA report, and urgent looks 66.7% instead of 50.0% | `test_p12_sql_sla_counts_unanswered_tickets_as_missed` |
| `bridge-not-merged` | 2 | each row joins the first matching group, so a row linking two groups does not merge them, and the result depends on row order | `test_p12_data_dedupe_merges_through_a_bridging_row`, `..._is_independent_of_row_order` |
| `non-compliant-fallback` | 3 | during an outage, falls back to any healthy endpoint, including a public API or a US region | `test_p12_design_an_outage_*` |
| `budget-checked-after` | 3 | spends, then checks: always one call over, and refused calls are counted as spent | `test_p12_design_spend_never_passes_the_limit` |
| `pii-in-logs` | 3 | logs the received email unredacted | `test_p12_design_logs_hold_no_personal_data` |

`diff -r solution/src starter/src` shows only these lines.

## Concepts in this project

**Idempotent upsert, last write wins.** `ON CONFLICT (id) DO UPDATE ... WHERE excluded.updated_at >
records.updated_at` (`task1_sync/store.py`, line 31) makes writing a page any number of times, in any order,
give the same table. `INSERT OR IGNORE` is repeatable but loses updates. `INSERT OR REPLACE` takes updates
but lets an old replayed version overwrite a new one.

**One transaction for data and checkpoint.** `with self._db:` (`store.py`, line 54) commits the page and the
cursor together. A crash can leave neither or both, never "cursor moved, page lost". This is the same rule as
the transactional outbox: the state change and the record of it go in one commit.

**Cursor pagination as a resumable checkpoint.** `cursor = store.cursor()` (`sync.py`, line 60). The cursor
encodes the last `(updated_at, id)` served, so it doubles as a high-water mark. A later run costs about c / p
requests for c changes at page size p, instead of n / p for everything.

**Two errors, two policies.** `except RateLimited` (`sync.py`, line 84) waits exactly `Retry-After` and does
not count as a failure. A 503 gets exponential backoff with full jitter, capped (`RetryPolicy.delay`, line
30), and gives up after five attempts so an outage is visible.

**Dependency injection for time.** `sync(..., sleep=..., jitter=...)` and `FakeClock`: the tests check exact
waits (`[0.5, 1.0, 2.0]`) in milliseconds. `RecordsSource` (`sync.py`, line 18) is a `Protocol`, so the
test's `CrashAfter` wrapper stands in for the API with no mocking library.

**Batching lookups with a hash map.** `_versions` (`store.py`, line 79) reads the stored versions for a whole
page in one `IN (...)` query, then classifies each record in O(1). That is O(p) per page instead of p round
trips.

**Window functions and ties.** `RANK() OVER (PARTITION BY region ORDER BY tickets DESC)`
(`task2_data/queries.py`, line 20), filtered in an outer query because windows are computed after `WHERE`.
`ROW_NUMBER` breaks ties arbitrarily, and `DENSE_RANK` leaves no gap. One sort per partition: O(a log a).

**Outer joins keep the rows that matter.** `LEFT JOIN first_reply` (`queries.py`, line 46) keeps tickets
with no reply, and `COALESCE(... , 0)` counts them as missed. An inner join silently improves the SLA.

**Exact time arithmetic.** `unixepoch(...)` differences in whole seconds (`queries.py`, line 43). Floating-
point `julianday` days put a reply at exactly 60 minutes on either side of the boundary.

**Connected components with union-find.** `UnionFind` (`task2_data/dedupe.py`, line 48), with path halving in
`find` (line 52). Shared emails and phones are edges, and a person is a component. Building it is O(n alpha(n)),
in one pass and independent of row order. A greedy "join the first matching group" pass is O(n) too, but wrong.

**Merge without losing data.** `replace(newest, email=..., phone=...)` (`dedupe.py`, line 82) keeps the newest
row and fills its blanks from older rows. `Contact` is a frozen dataclass, so a merge creates a new record
instead of mutating an input.

**Constraints as code, with no forbidden fallback.** `choose_endpoint` (`task3_design/constraints.py`, line
40) returns the first endpoint that is healthy and compliant, or raises. The caller turns the exception into
a hand-off to a person. This is the strategy pattern with a hard filter.

**Check, then spend.** `if self.spent_eur + cost_eur > self.limit_eur: return False` (`budget.py`, line 15)
keeps "spent <= limit" true at all times. Money is `Decimal`, because floating-point sums drift.

**Redact what leaves the boundary.** `PATTERNS` (`redact.py`, line 8) masks emails, policy numbers and phones
in that order, and every log line goes through it. The model, inside the boundary, sees the original.

**The design's numbers are tested.** `PLAN` (`proposal.py`, line 22) is the cost table from `DESIGN.md`.
`test_p12_design_the_proposal_honours_the_customer_rules` fails if an endpoint or a price change breaks a
constraint or the budget.
