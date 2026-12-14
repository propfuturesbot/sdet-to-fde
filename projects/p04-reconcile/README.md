# Project 4: "Our ticket numbers do not match billing"

Helios's finance team says billing and the helpdesk disagree about how many tickets each customer raised. You
build a reconciliation pipeline that compares the two systems, finds every difference, explains each one with
evidence, and writes the report the customer reads (Part 4, "Data and SQL", lessons 4.26 to 4.38).

## The two systems

| | helpdesk (`helpdesk.db`) | billing (`billing.db`, also in Postgres under Docker) |
|---|---|---|
| customers | `accounts(id, name, timezone, ...)` | `customers(id, name, helpdesk_account_id, timezone)` |
| tickets | `tickets(id, account_id, created_at UTC, ...)` | `daily_ticket_usage(customer_id, day, tickets)` |
| a "day" | midnight to midnight UTC | midnight to midnight in the account's own time zone |

## Run it

```bash
uv run helios seed                                   # writes data/generated/helpdesk.db and billing.db
PYTHONPATH=projects/p04-reconcile/solution/src uv run python -m reconcile \
    --helpdesk data/generated/helpdesk.db --billing data/generated/billing.db --out report.md
make up                                              # optional: billing in Postgres (localhost:5432, course/course)
PYTHONPATH=projects/p04-reconcile/solution/src uv run python -m reconcile --postgres --out report.md
```

Use `starter/src` instead of `solution/src` for your own version. The command writes `report.md` and
`report.json` and exits 1 while any difference is unexplained. Postgres settings come from `PG_DSN`
(`postgresql://user:password@host:port/db`) or `PGHOST`/`PGPORT`/`PGUSER`/`PGPASSWORD`/`PGDATABASE`; the
defaults match `compose.yaml`.

## Layout

```text
solution/src/reconcile/   the finished pipeline           starter/src/reconcile/   the same, with two planted bugs
  sql/*.sql               every query, commented           tests/golden/            a ten-ticket dataset you can check by hand
  db.py                   SQLite and Postgres, one API     tests/test_p04_*.py      golden, full seed, SQL, report, Postgres
  reconcile.py            steps 1-3 and the two rules
  report.py               Markdown and JSON
  cli.py                  python -m reconcile
```

The data checker you build alongside (testkit tool #4) lives in `testkit/data_checker/`.

## What you do

1. **Step 1, totals.** Both systems say 2,500 tickets. Then compare per account: on the starter, six accounts
   or customers disagree. Equal totals prove little.
2. **Step 2, rows on one side only.** Count per (account, day) on both sides and diff them: 1,118 rows differ
   at first sight (430 billing only, 420 helpdesk only, 268 with different counts).
3. **Fix time-zone drift** (`ticket_day`): count each ticket on its account's local day, as billing does.
4. **Fix the duplicate customers** (`find_duplicate_customers`): three billing customers (`cus_9107`, `cus_9123`,
   `cus_9141`) are helpdesk accounts under a second id. Merge them by a rule you can state in one sentence.
5. **Step 3, explain everything.** The goal: 0 unexplained differences (1,016 explained by time zones, 118 by
   duplicates; 16 needed both fixes).
6. Write the report. `course/p04/reconciliation-report-example.md` is what good looks like.

```bash
uv run pytest -q projects/p04-reconcile --tree starter   # the bug-catching tests fail (xfail) on the starter
uv run pytest -q projects/p04-reconcile testkit/data_checker
```

## Concepts in this project

**Source of truth.** Two systems disagree; someone must decide which one is right before anything is "fixed".
Billing decides what a customer pays, so billing's definitions (local day, one customer per company) win, and
the helpdesk's numbers are transformed to match, never the reverse. Write that decision down in the report.
`Billing (source of truth for what is charged)` in `report.py`.

**A staged, idempotent pipeline.** Extract (run the SQL) → transform (count) → compare → explain → report.
Each stage is a plain function, the pipeline only reads (SQLite opens with `mode=ro`), and every list is sorted,
so running it twice gives a byte-identical report. Re-running after a fix is always safe, which is what lets a
customer rerun it every night. `self._conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)`.

**GROUP BY, in SQL and with a dict.** Grouping is "one bucket per key, add each row to its bucket": the SQL
`GROUP BY account_id, date(created_at)` and the Python `Counter((t["account_id"], day_of(...)) for t in tickets)`
do the same thing in one pass, O(n). The SQL test `test_utc_day_query_agrees_with_python` proves they agree.

**Hash join vs nested-loop join.** Re-keying billing rows by helpdesk account is a join of usage with customers.
Comparing every usage row with every customer is a nested loop, O(n·m); building a dict of customers first and
looking each row up is a hash join, O(n + m). Databases choose between these (and an index lookup, O(log n) per
row, when the join key is indexed, as primary keys are). `counts[(to_account.get(customer, customer), u["day"])]`.

**How a join multiplies or drops rows.** Joining on a column that repeats multiplies rows (totals double); an
INNER JOIN drops rows with no partner (totals shrink). `billing_usage.sql` joins on the customers' primary key
(cannot multiply) with a LEFT JOIN (cannot drop), and `helpdesk_orphan_tickets.sql` counts what
`helpdesk_ticket_times.sql`'s INNER JOIN would drop, so no row disappears silently.

**Set difference for "rows on one side only".** With both sides as dicts keyed by (account, day), the rows only
in the helpdesk are `helpdesk.keys() - billing.keys()` and vice versa; keys in both with different values are
count differences. Hash sets make each of these O(n + m). `keys = helpdesk.keys() | billing.keys()` in `compare`.

**Time zones.** A day is not a fixed span of time: 2026-11-03 23:45 UTC is 4 November in Kolkata and still
3 November in Los Angeles. Store UTC, convert at the edge, and bucket by the day the business means.
`parse_utc(created_at).astimezone(ZoneInfo(timezone)).date()`.

**NULL.** NULL means "unknown", so `= NULL` is never true; only `IS NULL` finds the three unlinked customers.
`COUNT(column)` and `SUM` skip NULLs, which is why `billing_total.sql` wraps `SUM` in `COALESCE(..., 0)`.

**Normalisation keys for duplicate matching.** Two spellings of one company share a key: case, punctuation and a
trailing "Inc" removed, plus the time zone. Indexing accounts by that key makes matching O(n + m) and every match
explainable in one sentence. Fuzzy matching (edit distance between every pair) would be O(n·m) and would guess;
an ambiguous key is left unmerged on purpose. `by_key[(normalise_name(a["name"]), a["timezone"])].append(a)`.

**Parameters, not string building.** Values go to the driver separately from the SQL text, so
`x' OR '1'='1` is just a strange account id. Table names cannot be parameters, so the data checker checks them
against `sqlite_master` first. `WHERE account_id = :account_id` in `helpdesk_tickets_for_account.sql`.

**Attributing differences to causes.** Step 3 runs the comparison four ways (no fix, each fix alone, both) and
credits each first-sight difference to the fix that removes it. That turns "the numbers now match" into "these
1,016 rows were time zones, these 118 were duplicates", which is what the customer needs. `explain()`.

**Golden dataset.** Ten hand-written tickets where every answer is known, including the 23:45 UTC ticket, make
query bugs visible in seconds; the full seed then proves the result at scale (`tests/golden/`).

**The data checker: strategy pattern.** Each check (row count, unique, not null, references, range, allowed
values, drift) is a small class with one method, `run(tables) -> CheckResult`; a runner holds a list of them and
never asks which kind it has. A new check is a new class, not an edit to the runner. The checks are built from a
declarative spec (plain JSON), so the rules are data. `return [check.run(rows) for check in checks]`.

**Snapshots for drift.** Some failures are only visible over time: every row valid, but 40% fewer of them. Save
row counts and value shares as JSON after each run and compare the next run against it (total variation
distance for distributions). `checks.Drift`.

## Tests

`--tree solution` (default): all pass (one Postgres test is skipped when no Postgres is reachable).
`--tree starter`: the tests marked `@pytest.mark.catches("timezone-drift")` or `("duplicate-customers")` fail
as expected (strict xfail); everything else passes.
