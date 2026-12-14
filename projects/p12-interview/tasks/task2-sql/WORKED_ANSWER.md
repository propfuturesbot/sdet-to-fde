# Practice task 2: worked answer

The answers are in `solution/src/interview/task2_data/` (`queries.py` and `dedupe.py`), and the tests are in
`tests/test_p12_data.py`. Every expected number can be checked by hand against `data/support.sql`; the
comments in that file give each ticket's wait.

## A method for timed SQL

1. **Say the grain of the answer first.** "One row per region and account" or "one row per priority".
   Most wrong answers have the wrong grain: a join that multiplies rows, or a filter that drops them.
2. **Build it as CTEs, one idea per step,** and run each step as you go. A CTE you can `SELECT * FROM` is a
   checkpoint you can show the interviewer.
3. **Name the traps out loud before you write the line they live in:** ties, NULLs, rows with no match,
   boundaries (`<` or `<=`), time zones, duplicates.
4. **Check against a number you can count by hand.** Pick one group and count it from the raw rows.

## Q1. Top accounts per region

> "The grain is one row per account, ranked inside its region. Step one counts tickets per account. Step two
> ranks inside each region. Step three keeps rank two or better. The trap is ties: 'top two' with a tie at
> second place is three accounts, so I need `RANK`, not `ROW_NUMBER`."

```sql
WITH counts AS (
    SELECT a.region, a.id AS account_id, a.name, COUNT(*) AS tickets
    FROM tickets AS t
    JOIN accounts AS a ON a.id = t.account_id
    GROUP BY a.region, a.id, a.name
),
ranked AS (
    SELECT counts.*, RANK() OVER (PARTITION BY region ORDER BY tickets DESC) AS rank
    FROM counts
)
SELECT region, rank, account_id, name, tickets
FROM ranked
WHERE rank <= :top
ORDER BY region, rank, account_id
```

| Function | Ties at 2nd place (3, 3) | Next rank after the tie |
|---|---|---|
| `ROW_NUMBER` | 2, 3: one of them is dropped, and which one depends on the sort | 4 |
| `RANK` | 2, 2: both kept | 4 (a gap) |
| `DENSE_RANK` | 2, 2: both kept | 3 (no gap) |

> "`RANK` or `DENSE_RANK`? For the top two here they agree. They differ after a tie: for the top three in the
> EU, `RANK` gives Alder, Birch and Cedar (Dune is rank 4), while `DENSE_RANK` adds Dune at rank 3. 'The top
> three accounts' means positions, so `RANK`. I would confirm that with the interviewer rather than guess."

Why the filter is in an outer query: a window function is computed after `WHERE`, so `WHERE RANK() ... <= 2`
is not allowed. Ranking in a CTE and filtering outside it is the standard pattern. The `JOIN` (not `LEFT
JOIN`) drops Heron Labs, which has no tickets, as asked.

**Check by hand:** the EU has Alder 4, Birch 3, Cedar 3 and Dune 1. That gives ranks 1, 2, 2, 4, and three rows
are returned. The starter's `ROW_NUMBER` returns Alder and Birch only, and the tie-break on `account_id`
hides the problem because the output looks tidy.

**Cost:** one scan of `tickets` and a hash aggregate: O(t). Then a sort per region for the window: O(a log
a) for a accounts.

## Q2. First-response SLA

> "The grain is one row per priority, but the work is per ticket: each ticket's first agent reply, and
> whether it was within target. Then I aggregate. Traps: notes are not replies; a later reply must not
> replace the first one; tickets with no reply must stay in the count; and the boundary is inclusive."

```sql
WITH targets (priority, minutes) AS (
    VALUES ('urgent', 60), ('high', 240), ('normal', 480), ('low', 1440)
),
first_reply AS (
    SELECT ticket_id, MIN(at) AS first_at
    FROM ticket_events
    WHERE kind = 'agent_reply'
    GROUP BY ticket_id
),
waits AS (
    SELECT t.priority, g.minutes AS target,
           COALESCE(unixepoch(f.first_at) - unixepoch(t.created_at) <= g.minutes * 60, 0) AS within
    FROM tickets AS t
    JOIN targets AS g ON g.priority = t.priority
    LEFT JOIN first_reply AS f ON f.ticket_id = t.id
)
SELECT priority, COUNT(*) AS tickets, SUM(within) AS within_target,
       ROUND(100.0 * SUM(within) / COUNT(*), 1) AS percent
FROM waits
GROUP BY priority, target
ORDER BY target
```

Line by line, the reasoning:

- **`targets` as a `VALUES` CTE.** The targets are data, not `CASE` branches. When the customer changes one,
  you edit a row. In production this would be a table.
- **`MIN(at)` per ticket.** The first reply. Because times are ISO 8601 UTC text, the smallest string is the
  earliest time. If you needed the whole first-reply row (for example, who sent it), you would use
  `ROW_NUMBER() OVER (PARTITION BY ticket_id ORDER BY at)` and keep `= 1`. For the time alone, `MIN` is
  simpler and does the same job.
- **`LEFT JOIN first_reply`.** This is the whole question. With an inner join, tickets 4, 9 and 13 (no
  agent reply) disappear, and the team looks better than it is. Urgent goes from 50.0% to 66.7%, and normal
  from 50.0% to 100.0%. The starter has this bug. It is the most common SLA mistake in real reports, and it
  always makes the numbers look better.
- **`COALESCE(..., 0)`.** With no reply, the comparison is `NULL`, and `SUM` would skip it. `COALESCE` turns
  it into an explicit miss.
- **`unixepoch(...)`, compared in seconds.** `julianday` differences are floating-point days. Exactly 60
  minutes can come out as 59.99999 or 60.00001, and ticket 8 (replied at exactly 60:00) would flip. Integer
  seconds have no such edge.
- **`100.0 *`** forces real division. `100 * 2 / 4` in integer arithmetic is fine here by luck, but `2 / 3`
  is 0.
- **`GROUP BY priority, target`, `ORDER BY target`.** Order from the tightest target to the loosest, as asked,
  without a `CASE` in the `ORDER BY`.

**Check by hand (urgent):** tickets 1 (40 min, within), 2 (the note at 10 min does not count; the reply at 90
min misses), 8 (exactly 60, within) and 13 (no reply, missed). That is 2 of 4, or 50.0%.

**Cost:** one pass over events, O(e), plus a hash join to tickets, O(t), then the aggregate.

## The data task: duplicates are a graph problem

> "Rows are nodes. A shared email or a shared phone is an edge. 'The same person, transitively' is a
> connected component. So this is union-find, or a BFS over the graph. I will use union-find, because it
> works in one pass and does not need the edges stored."

`dedupe.py`, step by step:

1. **`match_keys`** normalises: email trimmed and lowercased; phone reduced to digits, keeping the last 10;
   shorter phones are not trusted (`010-0005` could be anyone). The prefixes `email:` and `phone:` keep a
   phone number from ever matching an email address.
2. **`group_duplicates`** keeps `first_with_key: dict[key, row index]`. For each key of each row, it either
   remembers the row or unions the row with the first row that had the key. Each row is unioned with at
   most one earlier row per key, so there are O(n) unions in total.
3. **`UnionFind.find`** uses path halving, so the trees stay flat and each operation is close to constant:
   O(alpha(n)). That makes the whole grouping O(n alpha(n)), which is O(n) in practice.
4. **`merge`** sorts each group newest first, takes the newest row, and fills a blank email or phone from the
   newest row that has one. Ana's newest row (c2) has no phone, so the merged record takes c1's phone. A
   merge that loses data the customer had is worse than no merge.

**Why the starter is wrong.** It puts each row into the group of the first key it has seen before. Rows c5
(Cleo's email, phone ...03), c6 (phone ...04) and c7 (Cleo's email and phone ...04) arrive in that order. c7
joins c5's group through the email, and c6 is left alone, although c7 links them. Its result also depends on
row order: `test_p12_data_dedupe_is_independent_of_row_order` reverses the rows and gets a different answer.
Union-find merges both groups when the bridging row arrives, in any order.

**What I would ask the customer:** is a shared phone really enough? (Families and offices share phones.)
Should a name mismatch block a merge? (Ben Osei and B. Osei share a phone.) Rows c9 and c10 have the same
name and nothing else in common, so they are not merged. I would list them as "possible duplicates" for a
person to review rather than merge them on a name.

| Step | Cost |
|---|---|
| keys and unions | O(n alpha(n)) |
| grouping by root | O(n) |
| merging | O(n log n) for the sorts inside the groups (small groups make it close to O(n)) |
| memory | O(n) for the key map and the parent array |
