# Project 2: instructor notes (the ticket analyzer)

The starter (`projects/p02-ticket-analyzer/starter/src/ticket_analyzer/`) is the solution with three planted
bugs. Everything else is identical (`diff -r solution/src starter/src` shows only these lines). The starter
runs and prints a summary; the numbers are wrong, which is the point.

## The planted bugs

| Bug (marker) | Where | What the starter does | The fix |
|---|---|---|---|
| `empty-rows-counted` | `load.py`, `load_backlog` | no `is_empty` check: a row of only commas becomes a ticket with blank fields; `empty_rows` stays 0 | `if is_empty(cleaned): backlog.empty_rows += 1; continue` before validation |
| `malformed-rows-miscounted` | `normalise.py`, `find_problem` | checks only for the repeated header: rows with no status are counted under a blank status `""`, rows with a bad id or unknown status are counted, and the `31/11/2026` row is counted and then **crashes** the summary when its date is parsed (default `--as-of`) | reject: bad/missing id, missing status, unknown status, unparseable `created_at`, each with a reason |
| `status-not-normalised` | `normalise.py`, `normalise_status` | returns the status unchanged, so `open`, `Open `, `OPEN` and `open ` count separately, and the open backlog and the oldest-open list miss the messy ones | `return status.strip().lower()` |

Lessons: "Seeded bug: empty rows break the count" (bug 1), "Seeded bug: malformed rows" (bug 2), "What
correct count means when rows are broken" (the golden tests). Bug 3 surfaces in "Counting tickets by status
and priority" and "String methods you will use every day".

What students see on the starter with `data/backlog-small.csv --as-of 2026-12-01`: 21 tickets instead of 15,
`by_status` with ten keys (`""`: 5, `Open `, `OPEN`, `open `, `Pending`, `Closed` ...), a backlog of 5
instead of 9, and the 118-day-old ticket #10003 (`Open `) missing from the oldest list. Without `--as-of`
the starter stops with `error: time data '' does not match format ...` (an empty row's date): a good
traceback-reading moment if they run the functions directly.

## Planted rows in the data

`data/backlog.csv` (from `scripts/make_backlog.py`, fixed ids, no randomness), 2,505 data lines:

- 3 empty rows (only commas) after tickets 10400, 11500, 12300, and one blank line after 10900 (the `csv`
  module skips a truly blank line by itself; ask students why that one never shows up anywhere);
- 3 rows with no status: tickets 10250, 11777, 12404;
- ticket 11130 with `created_at` = `31/11/2026` (day first, and 31 November does not exist);
- the header line repeated after ticket 11250;
- messy statuses: tickets with `id % 40 == 7` get `"Open "`/`"Closed "` with a trailing space,
  `== 19` upper case, `== 33` capitalised (about 190 rows).

Correct result: 2,496 tickets, 5 rejected rows (3 missing status, 1 bad date, 1 header), 3 empty rows.

`data/backlog-small.csv`, 21 data lines: 15 good tickets, empty rows on lines 5, 14 and 23, missing status
on lines 8 and 21, the repeated header on line 10, `31/11/2026` on line 13, statuses `Open `, `OPEN`,
`Pending`, `Closed`, `open `, and a quoted subject containing a comma (line 9).

## Tests

- Solution: 55 passed. Starter (`--tree starter`): 37 passed, 18 xfailed (every `catches` test fails, nothing
  else does).
- Golden numbers for `backlog-small.csv` (as of 2026-12-01): 15 tickets; status open 6, pending 3, solved 3,
  closed 3; backlog 9; priority normal 6, low 4, high 3, urgent 2; oldest open #10003 at 118 days.

## Points to draw out

- "Correct count" is a decision: we chose skip empty, reject and list broken, count only trusted rows. Have
  students write the rule in the README before they write the test.
- The CI workflow in `ci-example/ci.yml` goes in their own repository; break a test on purpose and read the
  red build together ("Reading a red build").
- The deliverable is `course/p02/backlog-summary-example.md`: the solution's Markdown for `backlog.csv`.
