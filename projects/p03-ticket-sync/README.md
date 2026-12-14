# Project 3: the ticket sync service

Helios asks: **"Sync tickets from our helpdesk into your service."** You build a small service that pulls every
Helios ticket through the API, keeps a copy in its own database, serves it over HTTP, and stays current through
signed webhooks. Then you prove it survives what real APIs do: rate limits, expiring tokens, slow answers,
missing pages, schema changes, forged and duplicated events.

You also build the harness for it: a mock helpdesk with fault switches (`testkit/mock_helpdesk/`), written by
hand before you meet a tool like WireMock.

## What is here

| Path | What it is |
|---|---|
| `starter/src/ticket_sync/` | where you start: it runs and syncs, but three planted bugs lose or duplicate data |
| `solution/src/ticket_sync/` | the finished service |
| `tests/` | unit tests with a faked API, contract checks, the mock helpdesk with each fault, the real Helios end to end |
| `../../testkit/mock_helpdesk/` | the mock helpdesk (testkit tool #3) and its own tests |

One module per job, each with one reason to change:

```
models.py    the Ticket model (Pydantic): the only place that knows the Helios ticket shape
auth.py      OAuth client credentials: fetch, cache and renew the token
client.py    HelpdeskClient: pages, retries (RetryPolicy), timeouts, concurrency limit
store.py     TicketStore (SQLite) behind the TicketRepository protocol: upsert by id, sync state
sync.py      run_sync: everything changed since the watermark, upserted
webhooks.py  X-Helios-Signature verification
service.py   FastAPI: GET /tickets, GET /tickets/{id}, POST /sync, POST /webhooks/helios
cli.py       python -m ticket_sync sync | serve
```

## Run it against Helios

Start Helios (`make up`, or `make dev` without Docker). It listens on http://localhost:8000. Then, from the
repository root, with the example credentials from `helios/credentials.example.json`:

```bash
export PYTHONPATH=projects/p03-ticket-sync/solution/src     # starter/src for your own version
export TICKET_SYNC_HELIOS_URL=http://localhost:8000          # the default
export TICKET_SYNC_CLIENT_ID=helios-demo-client             # the default
export TICKET_SYNC_CLIENT_SECRET=demo-secret-not-real-0001  # fake, example only; never commit a real one
export TICKET_SYNC_DB=tickets.db                             # the default

uv run python -m ticket_sync sync          # first run: 2,500 tickets
uv run python -m ticket_sync sync          # second run: reads the boundary ticket again, changes nothing
uv run python -m ticket_sync sync --full   # ignore the watermark, read everything again
```

Then flip Helios's faults and watch the sync react:

```bash
uv run helios faults set token_ttl_seconds=5      # the token expires mid-sync: a new one is fetched
uv run helios faults set rate_limit_per_minute=10 # 429s: the client waits for Retry-After
uv run helios faults set missing_page=true        # page 3 is 404: the sync stops, nothing is marked done
uv run helios faults set schema_v3=true           # schema drift: the sync stops and names the field
uv run helios faults reset
```

To receive webhooks, register one (the secret comes back once) and start the service with it:

```bash
TOKEN=$(curl -s -X POST localhost:8000/oauth/token \
  -d grant_type=client_credentials -d client_id=helios-demo-client -d client_secret=demo-secret-not-real-0001 \
  | python -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')
curl -s -X POST localhost:8000/api/v2/webhooks -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"url": "http://host.docker.internal:8100/webhooks/helios", "events": ["ticket.*"]}'
export TICKET_SYNC_WEBHOOK_SECRET=whsec_...      # the "secret" from that answer
uv run python -m ticket_sync serve --port 8100   # then open http://localhost:8100/docs
```

(Use `http://localhost:8100/...` as the webhook URL when Helios runs with `make dev` instead of Docker.)

## Test it

```bash
uv run pytest -q projects/p03-ticket-sync testkit/mock_helpdesk   # the solution and the mock: all pass
uv run pytest -q projects/p03-ticket-sync --tree starter           # the starter: the bug-catching tests xfail
```

Tests marked `@pytest.mark.catches("...")` exist to catch a planted bug. Against the starter they must fail
(they show as `xfail`); fix a bug and its tests start passing, which turns them into `XPASS(strict)` errors
until you run against the solution tree again. Nothing touches the network and nothing really sleeps: the
client and both servers take a `FakeClock`, so a 60-second Retry-After costs no time. The whole run takes
about two seconds.

## Concepts in this project

**Cursor pagination, not offsets.** `?page=7` means "skip 300 rows", so a ticket created while you read shifts
every later page and you skip or repeat rows. A cursor means "after (updated_at, id) X", which stays correct
while data changes, and the server finds it with an index seek: O(log n) per page instead of O(offset).
The loop must keep the last page, the one whose `next_cursor` is null. `client.py`, `iter_pages`:
`yield page.tickets` comes *before* `if page.next_cursor is None: return`.

**Idempotency: upsert by key.** A sync that is retried, re-run or overlaps a webhook writes the same ticket again.
With `INSERT` that is a second row; with `INSERT ... ON CONFLICT (id) DO UPDATE` it is a no-op, so every caller
above the store may retry freely. `store.py`, `SAVE`. For calls with side effects on the server (Helios refunds),
the same idea is the `Idempotency-Key` header: same key, same result. Ticket creation has no such key, so
`create_ticket` only retries failures that certainly created nothing (`idempotent=False` in `client.py`).

**Last writer wins, by the source's clock.** Events can arrive out of order, so "newest" must come from the data
(`updated_at`), not from arrival time. The upsert only overwrites when `excluded.updated_at > tickets.updated_at`;
an older event is answered `stale` and dropped. Fixed-width ISO strings compare in time order, so this is a plain
string comparison in SQL.

**Retries with exponential backoff and jitter.** A failed call is retried after 0.5 s, 1 s, 2 s ... (capped),
giving a struggling server room to recover; half of each wait is random so many clients do not retry in lockstep.
A server's `Retry-After` beats our own guess. `client.py`, `RetryPolicy.backoff`:
`ceiling / 2 + self.jitter() * ceiling / 2`. The policy is a small strategy object: swap it to change behaviour.

**Rate limiting with a token bucket.** The mock helpdesk limits requests with a bucket of `capacity` tokens that
refills at `rate` per second; each request takes one, an empty bucket answers 429 with the seconds until the next
token. The refill is computed when a request arrives, from the elapsed time, so it is O(1) time and memory with no
background timer. `testkit/mock_helpdesk/src/mock_helpdesk/app.py`, `TokenBucket.take`:
`self.tokens = min(self.capacity, self.tokens + (now - self.updated) * self.rate)`. On our side, an
`asyncio.Semaphore` caps requests in flight (`client.py`, `self._slots`), so concurrency never turns into a burst.

**OAuth client credentials and token renewal.** The service trades its client id and secret for a short-lived
token, caches it, renews it a little before `expires_in`, and still handles a 401 `token_expired` by fetching a new
one and retrying once (clocks disagree, servers restart). `auth.py`, `get_token`; `client.py`, the 401 branch.

**At-least-once delivery, so receivers must be idempotent.** Helios retries a webhook until it gets a 2xx, so the
same event can arrive twice; it can also arrive after a newer one. The receiver verifies, upserts and answers 200
even for a duplicate (an error would only cause another retry). `service.py`, `helios_webhook`.

**HMAC signatures and replay windows.** Anyone can POST to a public URL. `X-Helios-Signature` is an HMAC-SHA256 of
`"<t>.<raw body>"` with a secret only Helios and we hold, so a forged event cannot carry a valid one. The timestamp
is inside the signed text; rejecting anything more than five minutes from now stops a captured request from being
replayed later. Compare with `hmac.compare_digest` (constant time). `webhooks.py`, `verify`.

**Incremental sync with a watermark.** Each run asks for `updated_since=<newest updated_at stored>`, taken from
Helios's timestamps (not our clock, so skew cannot open a gap). The filter is inclusive, so the boundary ticket is
read again and the upsert makes that harmless. The watermark moves only after a run succeeds. `sync.py`.

**Fail loudly on schema drift.** The Ticket model forbids unknown fields and requires every known one. When Helios
renames `requester_email`, the sync stops with an error naming both fields, instead of storing blank emails that
nobody notices for a month. `models.py`, `ConfigDict(extra="forbid")` and `parse_ticket`.

**Dependency injection.** The HTTP transport, the clock and the sleep function are constructor arguments
(`HelpdeskClient(..., transport=, sleep=, clock=)`), and the service takes its store and a client factory. Tests
pass an in-process ASGI app, a fake clock and a fake sleep; production passes nothing and gets the real ones.

**A repository interface.** `TicketRepository` (a `typing.Protocol` in `store.py`) is the five methods the sync and
the API need. SQLite implements it today; a Postgres store could replace it without touching `sync.py` or
`service.py`.

**Sets and dicts for dedup.** "Did we already store this ticket?" is a hash lookup on the primary key (O(1)
average in a dict, O(log n) in SQLite's B-tree), never a scan. The tests check for duplicates the same way:
`COUNT(*) - COUNT(DISTINCT id)` must be 0.
