# Practice task 1: worked answer

The finished code is in `solution/src/interview/task1_sync/`, and the tests are in `tests/test_p12_sync.py`.
Below is the answer as a candidate would say it out loud, with the timings a 60-minute slot allows.

## Minutes 0 to 8: questions before code

> "Before I write anything, four questions. What identifies a record: `id` alone? Can `updated_at` ever go
> backwards, say after a restore on your side? Do deletes show up in this endpoint, or do I need another
> one? And roughly how many records are there, so I know whether the first sync is seconds or hours?"

The interviewer answers: `id`; no; deletes are out of scope; about two million. Each answer changes the
design. `id` is the upsert key. `updated_at` never moving backwards means the newest version wins by
`updated_at`. No deletes means I write that limitation down. Two million records at 50 a page is 40,000
requests, so being able to resume matters a lot more than a fast happy path.

> "Let me also read the fake API for two minutes, because its behaviour is the contract."

From reading it: the cursor is the last `(updated_at, id)` served, and `next_cursor` is returned even on the
last page. So the cursor from the last page I stored is also my checkpoint for the next run. I do not need a
separate `updated_since` watermark.

## Minutes 8 to 15: the tests first

I write the four tests that describe "correct" before touching `sync`:

- run twice, and the second run changes nothing (`test_p12_sync_twice_leaves_the_store_unchanged`);
- change one record, and the next run updates exactly it (`..._picks_up_a_changed_record`);
- crash after two pages, and the next run reads only the third (`..._resumes_after_a_crash_without_rereading`,
  with a small `CrashAfter` wrapper rather than a new feature in the fake);
- a 429 waits exactly `Retry-After` (`..._waits_out_a_429_for_exactly_retry_after`).

> "On the starter the resume test fails because `sync` always starts at `cursor = None`, and the change test
> fails because the store does `INSERT OR IGNORE`. That second one is the dangerous bug: the sync looks
> idempotent, because a second run changes nothing, but that is because it can never change anything."

## Minutes 15 to 35: the store

The key decision: **records and checkpoint in one transaction.**

> "If I store the page and then crash before saving the cursor, the next run reads the page again. That is
> harmless because the write is an upsert. If I save the cursor first and crash before the page, I lose the
> page forever. So both go in one `with self._db:` block, and then neither order can happen."

The upsert, in `store.py`:

```sql
INSERT INTO records (...) VALUES (...)
ON CONFLICT (id) DO UPDATE SET ... WHERE excluded.updated_at > records.updated_at
```

> "The `WHERE` makes it last-write-wins by `updated_at`, not by arrival order. If a page is replayed or an
> older version shows up, nothing changes. That is what makes the write idempotent rather than merely
> repeatable."

To report inserted, updated and unchanged, I read the stored versions of the page's ids with one
`IN (...)` query into a dict. That is one round trip and then O(1) per record: O(p) for a page of p. A query
per record would be p round trips.

## Minutes 35 to 50: the loop and the retries

`sync` reads `store.cursor()`, fetches, saves, and stops when `has_more` is false. `_fetch` handles two
different errors in two different ways:

| Error | What it means | What we do |
|---|---|---|
| `RateLimited(retry_after)` | "You are fine; come back in N seconds" | sleep exactly N; do not count it as a failure |
| `ServerError` (503) | "Something is wrong; maybe try again" | exponential backoff with full jitter, 0.5 s, 1 s, 2 s ... capped at 8 s; give up after 5 attempts |

> "Jitter is there so that a hundred clients that failed together do not all retry in the same
> millisecond. I inject `jitter` and `sleep` so the tests are exact: with jitter fixed at 1.0, the waits are
> `[0.5, 1.0, 2.0]`."

> "Giving up is a feature. After five failures we raise, the checkpoint stays at the last good page, and the
> next scheduled run picks up from there. Retrying forever would hide an outage from whoever is on call."

## Minutes 50 to 60: what I would say at the end

> "What is done: complete, idempotent, resumable, rate-limit aware, with tests for each. What I did not do:
>
> 1. Deletes. The API does not show them, so a record deleted at the vendor stays here. I would ask for a
>    deletes feed or run a weekly full id comparison.
> 2. The 429 loop has no cap. A server that keeps answering 429 forever would hold the sync. I would add a
>    total time budget per run.
> 3. Schema changes. The fake hands me `Record` objects; a real client parses JSON, and a renamed field
>    would fail somewhere deep. I would validate each page and stop with a message that names the field, as
>    we did in project 3.
> 4. Observability. I would log each page's counts and the cursor, and alert if a run has not succeeded in
>    an hour."

## Complexity

| Part | Cost |
|---|---|
| A full first sync of n records, page size p | n / p requests, O(n) writes |
| A later sync with c changes | about c / p + 1 requests, O(c) writes |
| Classifying a page | one query plus O(p) dict lookups |
| The fake API's listing | O(n log n) per call, because it sorts every time. That is fine for a test fake; a real API uses an index on `(updated_at, id)` |
| Memory | one page at a time, O(p) |

## Common mistakes this task is built to catch

- **`INSERT OR IGNORE` passed off as idempotency.** It is repeatable, but updates are lost.
- **`INSERT OR REPLACE` without a version check.** A replayed old page overwrites newer data.
- **Saving the checkpoint in its own transaction.** It works until the crash between the two writes.
- **One retry policy for every error.** Backing off on a 429 ignores what the server told you; waiting
  `Retry-After` on a 503 waits for a number that is not there.
- **`time.sleep` inside the code.** The tests then take minutes, and nobody runs them.
