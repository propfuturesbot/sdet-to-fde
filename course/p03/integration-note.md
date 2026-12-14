# Integration note: Helios tickets into the ticket sync service

To: the Helios integrations team. From: the forward deployed engineer. Status: ready for a pilot.

## What it does

The service copies every Helios ticket into its own database and keeps the copy current: an incremental sync
(`POST /sync`, or `python -m ticket_sync sync` on a schedule) pulls everything changed since the last
successful run, and the webhook receiver (`POST /webhooks/helios`) applies `ticket.created` and
`ticket.updated` events as they happen. Your team reads tickets from `GET /tickets` and `GET /tickets/{id}`.

A first sync of the current 2,500 tickets takes 25 requests at 100 per page; an hourly sync is usually one.

## Assumptions (please correct any that are wrong)

1. `updated_at` changes on every edit to a ticket and never goes backwards. The sync and the webhook receiver
   both use it to decide which version is newer.
2. `GET /api/v2/tickets?updated_since=` is inclusive (`>=`) and ordered by `updated_at, id`, as we observed.
   We read the boundary ticket again on every run on purpose; it is not stored twice.
3. A cursor stays valid for the length of one sync (minutes).
4. Webhooks are delivered at least once, may be duplicated, and may arrive out of order. We answer 200 to
   duplicates and to events older than what we hold, so Helios does not retry them.
5. Webhook timestamps are within five minutes of our clock. Events signed more than five minutes away are
   rejected as possible replays, so the two clocks must be kept in sync (NTP).
6. The rate limit is per client (120 requests per minute today). The sync keeps at most 4 requests in flight and
   waits for `Retry-After` on a 429.
7. Ticket deletions are out of scope: the API does not expose them, so a ticket deleted in Helios stays in our
   copy.

## What it does when things go wrong

| Situation | Behaviour |
|---|---|
| 429, 502, 503, 504, timeout, network error | retried up to 5 times, waiting `Retry-After` or 0.5 s, 1 s, 2 s ... with jitter |
| Token expires during a sync | a new token is fetched and the request retried once |
| Wrong credentials, or 401 `unauthorized` | the sync stops with an error naming the code; nothing is retried |
| A page answers 404, or any other 4xx | the sync stops. Pages already written are kept; the watermark does not move, so the next run reads them again harmlessly |
| A ticket in a different shape (for example `requester` instead of `requester_email`) | the sync stops and names the fields. Nothing from that page is stored. We need a code change before syncing again |
| Forged, unsigned or stale webhook | 401, not stored, logged |
| `POST /api/v2/tickets` fails with 503 or a dropped connection | not retried, because tickets take no `Idempotency-Key` and a retry could create a second ticket. The caller sees the error |

## Known limits

- **Deletions and merges are not synced** (see assumption 7). A periodic full sync (`--full`) refreshes every
  ticket but still cannot remove deleted ones.
- **Schema changes stop the sync by design.** That keeps bad data out, but it also means an announced API change
  needs a release on our side first. Please tell us before a field is renamed or removed.
- **One writer.** The store is a SQLite file for the pilot. Two sync processes at once are safe for the data
  (upserts) but waste requests; run one scheduler. For production we would move to Postgres behind the same
  repository interface.
- **No backfill from webhooks.** If the receiver is down longer than Helios keeps retrying, the next scheduled
  sync catches up; changes are visible within one sync interval at worst.
- **Creating tickets is not idempotent** at the Helios API (see the table above). An `Idempotency-Key` on
  `POST /api/v2/tickets`, as refunds already have, would let us retry those safely.

## What we found that the docs do not say

- The token endpoint also accepts JSON and HTTP Basic, not only a form body.
- `updated_since` is inclusive; the docs do not say which.
- A 503 carries `Retry-After: 1`, not only a 429.
- `GET /api/v2/tickets` returns `next_cursor: null` on a final page that is exactly full, so a client cannot
  assume "a short page means the end".

## How it was tested

Unit tests against a faked API, contract tests against the live response shapes, a mock helpdesk with each fault,
and end to end against an in-process copy of Helios with all 2,500 seeded tickets and every relevant fault switch
(token expiry, rate limit, 503s, missing page, schema v3, duplicated, out-of-order and forged webhooks). The suite
runs in about two seconds with no network.
