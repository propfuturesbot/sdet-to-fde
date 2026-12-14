# Practice task 1: sync a vendor's records (integration, 60 minutes)

This is what the candidate is given. Read it once, then set a timer for 60 minutes.

## The brief

A customer keeps its user records in a vendor's system. They want a copy in their own database, refreshed
every fifteen minutes, so their reporting stops depending on the vendor being up. You have the vendor's API
(a fake of it, `interview/task1_sync/api.py`) and an empty SQLite store.

Write `sync(api, store, sleep=...)` so that:

1. **Every record ends up in the store.** The API pages with an opaque cursor, at most `limit` records a page,
   ordered by `(updated_at, id)`. `has_more` says whether another page follows.
2. **It is idempotent.** Running it twice in a row leaves the store exactly as one run did. Running it after a
   record changed on the vendor's side updates that record and nothing else.
3. **It resumes.** If a run dies halfway (deploy, crash, network), the next run continues from the first page
   it did not store. It does not read everything again, and it never skips a page.
4. **It respects the rate limit.** The API allows a few requests per window. Over the limit it raises
   `RateLimited(retry_after=seconds)`. It also raises `ServerError` (a 503) now and then.
5. **It reports.** Return how many pages were read and how many records were inserted, updated and unchanged.

Inject `sleep` rather than calling `time.sleep`, so the tests run in milliseconds on `FakeClock`.

## What you start from

`starter/src/interview/task1_sync/`: the fake API (finished, do not change it), a store, and a first version
of `sync` that works on the happy path: one run, no changes, no limits. Run the tests against it:

```bash
uv run pytest -q projects/p12-interview/tests/test_p12_sync.py --tree starter
```

The four tests marked `catches` fail on the starter. Make them pass without breaking the rest.

## What the interviewer looks at

- Do you ask before you build? (What is the record's identity? Can `updated_at` go backwards? Are deletes
  visible? How big is the first sync?)
- Do you write the idempotency and resume tests before the code that makes them pass?
- Do you know where the transaction boundary is, and say why?
- Does your retry policy tell a 429 from a 503, and does it stop?
- At the end, do you say what you did not do and what you would do next?

You will not finish everything in 60 minutes, and that is expected. A working, tested core with a clear list
of what is left beats a larger untested one.
