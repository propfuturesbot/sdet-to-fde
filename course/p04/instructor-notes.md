# Project 4 instructor notes: "Our ticket numbers do not match billing"

## The planted bugs

Both live in `projects/p04-reconcile/starter/src/reconcile/reconcile.py`; everything else in the starter is
identical to the solution (`diff -r solution/src starter/src` shows only these two functions).

| Bug | Starter | Solution | How it shows up on the starter |
|---|---|---|---|
| `timezone-drift` | `ticket_day()` returns the UTC day | returns the account's local day (`zoneinfo`) | 1,016 of the 1,118 first-sight differences stay unexplained; the report's hint says "tickets of this account fall on a different day in UTC than in its local time zone". 636 tickets change day once fixed. |
| `duplicate-customers` | `find_duplicate_customers()` returns `[]` | matches unlinked billing customers to accounts by normalised name (trailing " Inc" stripped) + same time zone, exactly one candidate | `cus_9107`, `cus_9123`, `cus_9141` stay billing-only customers; step 1 shows six per-account total gaps (e.g. `acc_0023` 117 vs 59, `cus_9123` 0 vs 58). |

Headline numbers on the seed (`course/p04/reconciliation-report-example.md`): 2,500 tickets on both sides (the
grand totals match from the start, a point worth making), 1,118 (account, day) differences at first sight
(430 billing only, 420 helpdesk only, 268 count differs), 1,016 explained by time zones, 118 by duplicates
(16 need both), 0 unexplained.

## Which lesson catches which

| Lesson | What the student sees or does | Tests |
|---|---|---|
| 4.17-4.18 Dates, time zones | the 23:45 UTC ticket on three different days | `test_the_same_instant_is_three_different_days` |
| 4.19 NULL | `IS NULL` finds the unlinked customers | `test_null_link_found_with_is_null` |
| 4.13-4.14 Joins multiply / drop rows | LEFT vs INNER JOIN, orphan tickets | `test_left_join_keeps_every_usage_row`, `test_orphan_ticket_is_found` |
| 4.21 Parameters | an injection string returns nothing | `test_parameters_are_values_not_sql` |
| 4.22 Postgres | same reconciliation from Postgres | `test_postgres_billing_reconciles_like_sqlite` (skipped without Postgres) |
| 4.28 Step 1 | totals equal, per-account gaps on the starter | `test_totals_match*`, `test_every_account_total_matches_after_merging` (catches duplicates) |
| 4.29 Step 2 | 6 golden / 1,118 seed first-sight differences | `test_first_sight_differences` (both trees) |
| 4.30 Time-zone drift | fix `ticket_day` | `test_ticket_counts_on_the_accounts_local_day`, `test_moved_tickets_are_the_evidence`, `test_time_zone_drift_explains_four_rows`, `test_no_unexplained_difference_on_ordinary_accounts`, `test_cli_exits_zero_when_everything_is_explained` |
| 4.31 One customer, two ids | write the matching rule | `test_duplicate_customer_is_merged_with_evidence`, `test_rule_matches_name_and_time_zone`, `test_duplicates_merged_into_their_accounts`; the rule's limits: `test_rule_needs_the_same_time_zone`, `test_rule_never_merges_an_ambiguous_name` |
| 4.32 Step 3 | zero unexplained | `test_nothing_is_left_unexplained`, `test_zero_unexplained_differences` |
| 4.33 Golden dataset | `tests/golden/*.sql`, every number by hand | `test_p04_golden.py` |
| 4.34-4.36 Data checker | counts, uniqueness, nulls, references, ranges, drift | `testkit/data_checker/tests/`; the seed run fails exactly one check, `customers.helpdesk_account_id` not null (the same three customers) |
| 4.37 Source of truth | billing wins; written into the report header | discussion |
| 4.38 Deliverable | the report | `test_report_shows_every_step_with_evidence`, `course/p04/reconciliation-report-example.md` |

On the starter: `uv run pytest -q projects/p04-reconcile --tree starter` gives 28 passed, 11 xfailed, 1 skipped.

## Teaching points and likely mistakes

- **Fixing in the wrong direction.** Students sometimes convert billing's days to UTC. Billing has no times, only
  days, so that cannot work; and billing is the source of truth. Ask "who sends the invoice?"
- **Fuzzy matching.** Someone will reach for edit distance. Ask them to explain a fuzzy match to the CFO in one
  sentence, and what O(n·m) means at 50,000 customers. The exact rule plus "ambiguous is never merged" is safer:
  a wrong merge moves money, a missed one stays visible as a difference.
- **"Totals match, so we are done."** Step 1 on the seed matches perfectly; step 2 still finds 1,118 differences.
- **Explaining by deleting.** Filtering out the difference rows is not explaining them. The test
  `test_nothing_is_left_unexplained` checks that every first-sight difference is credited to a cause.
- **Pandera after the hand-written checker.** `with_pandera.py` checks the same spec; point out what it gives
  (one schema, all failures at once) and what it does not (cross-table references need the parent's keys passed
  in; drift needs a snapshot, so it stays ours).
- **The data checker's design.** Each check is a class with `run(tables) -> CheckResult`; the runner never asks
  which kind it holds. Have students add a check (for example "no future dates") without touching the runner.
