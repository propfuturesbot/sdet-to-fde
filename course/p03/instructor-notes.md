# Project 3: instructor notes (the ticket sync service)

The starter (`projects/p03-ticket-sync/starter/src/ticket_sync/`) is the solution with three planted bugs.
Everything else is identical: `diff -r solution/src starter/src` shows only the lines below. The starter runs
and syncs against a healthy Helios; it loses or duplicates data only on the paths the lessons exercise.

## The planted bugs

| Bug (marker) | Where | What the starter does | The fix |
|---|---|---|---|
| `last-page-dropped` | `client.py`, `iter_pages` | checks `if page.next_cursor is None: return` *before* `yield page.tickets`, so the final page (and a one-page listing) is never yielded. A full sync of Helios stores 2,450 of 2,500 with `page_size=50`; an incremental sync, whose changes all fit on one page, stores nothing | yield the page, then stop if the cursor is null |
| `retry-duplicates` | `store.py`, schema and `SAVE` | `id INTEGER NOT NULL` (no primary key) and a plain `INSERT`. The outcome is still computed from a `SELECT`, so the counts say `unchanged` while a second row is written. Re-runs, the boundary ticket of every incremental sync, and duplicated webhooks all add rows; `get()` returns the first (oldest) copy | `id INTEGER PRIMARY KEY` and `INSERT ... ON CONFLICT (id) DO UPDATE ... WHERE excluded.updated_at > tickets.updated_at` |
| `token-expires-mid-sync` | `auth.py`, `get_token`; `client.py`, `_request` | the token is fetched once and kept forever (no expiry check), and a 401 `token_expired` raises `AuthError` instead of fetching a new token. Any sync longer than the token lifetime crashes partway | renew when `clock() >= expires_at` (expires_in minus a margin), and on 401 `token_expired` call `auth.invalidate(token)` and retry that request once |

## Which tests catch which bug

| Bug | Tests (all in `projects/p03-ticket-sync/tests/`) | Lesson |
|---|---|---|
| `last-page-dropped` | `test_p03_client.py`: `reads_every_page_including_the_last`, `a_single_page_listing_is_not_empty`; `test_p03_sync_mock.py`: `sync_stores_every_ticket`; `test_p03_helios_e2e.py`: `helios_full_sync_then_a_second_run`, `helios_incremental_sync_picks_up_an_edit` | "Seeded bug: the last page goes missing" (Sync step 2) |
| `token-expires-mid-sync` | `test_p03_client.py`: `token_expired_fetches_a_new_token_and_retries_once`, `the_token_is_renewed_before_it_expires`; `test_p03_sync_mock.py`: `sync_survives_token_expiry` (mock fault `expire_token_after`); `test_p03_helios_e2e.py`: `helios_token_expires_mid_sync` (Helios `token_ttl_seconds=30`, 5 s per request) | "Seeded bug: the token expires mid-sync" (Sync step 4), "Harness fault: unauthorized and expired token" |
| `retry-duplicates` | `test_p03_store.py`: `writing_a_ticket_twice_keeps_one_row`, `the_newer_version_wins_whatever_the_order`; `test_p03_sync_mock.py`: `second_run_changes_nothing`, `rerun_after_a_failed_sync_does_not_duplicate`; `test_p03_service.py`: `duplicate_webhook_is_idempotent`, `out_of_order_webhooks_keep_the_newer`; `test_p03_helios_e2e.py`: `helios_missing_page_then_a_clean_rerun`, `helios_webhooks_duplicated_and_out_of_order` | "Seeded bug: the retry that duplicates tickets" (Sync step 5), "Critical thinking: what happens on the second run", Sync step 6 |

Overlaps students will notice (checked by applying each bug alone to the solution): with only
`last-page-dropped` present, `second_run_changes_nothing` also fails (the second run finds tickets the
first run dropped: a nice "why did a dedup test fail?" moment). With only `retry-duplicates` present,
`helios_full_sync_then_a_second_run` also fails (the boundary ticket is stored twice). Every other test fails
for exactly one bug. Suggested order: pagination, then tokens, then duplicates, as the lessons run.

Results: solution 62 passed; starter 45 passed, 17 xfailed; mock helpdesk 13 passed. About 2 s in all.

## The harness (testkit/mock_helpdesk)

Built in "Harness: a mock helpdesk server", then one fault per lesson. `POST /_faults` with JSON:

| Fault | Lesson | What the sync must do (test in `test_p03_sync_mock.py`) |
|---|---|---|
| `slow` (ms) | Harness fault: slow responses | finish when within the timeout; raise `HelpdeskError(network_error)` when not, store nothing |
| `rate_limited` + `refill_per_second` (token bucket) | Harness fault: rate limiting | wait exactly the server's `Retry-After` and finish |
| `unauthorized`, `expire_token_after` | Harness fault: unauthorized and expired token | stop with `AuthError`; survive expiry by renewing |
| `forged_webhook` | Harness fault: forged webhook | answer 401 and store nothing (`test_p03_service.py`) |
| `changed_schema`, `missing_page` | Harness fault: changed schema and missing page | stop loudly: `SchemaDriftError` naming the field; 404 with the watermark untouched |

The mock runs on an injected clock and sleep (`FakeClock`), which is the lesson on why time must be a dependency.
Point out the deliberate simplification: its cursor is an offset (fine for a fixed list), while Helios's real
cursor holds the last `(updated_at, id)`.

## Discussion prompts

- The second run re-reads one ticket. Why is inclusive `updated_since` the safe choice? (Two tickets updated in
  the same second as the watermark.)
- Why does the watermark come from Helios's `updated_at` and not from `datetime.now()` on our side?
- `create_ticket` does not retry a 503. What would have to change at Helios for it to be safe? (An
  `Idempotency-Key` on ticket creation, as refunds already have.)
- Helios `out_of_order_webhooks` holds back `ticket.created`. What would a receiver that trusted arrival order
  store?
