# Quillfield Freight (the capstone customer)

Quillfield Freight is a fictional regional less-than-truckload (LTL) carrier: five terminals (Chicago,
Indianapolis, Memphis, Atlanta, Dallas), twelve shipper accounts, about 400 live shipments. Its TMS
(transport management system) has a small HTTP API. Everything here is made up; all email addresses use
example.com / example.org.

This is what you are given for the capstone (Part 11). Start with `materials/brief.md`.

| Path | What it is |
|---|---|
| `materials/brief.md` | the sponsor's brief, as it arrived |
| `materials/interview-transcript.md` | the recorded kick-off call with four stakeholders |
| `materials/service-guide.md` | the customer-facing service guide |
| `materials/call-centre-report.md` | November's call centre numbers |
| `materials/exception-codes.csv` | the exception code list from the operations binder |
| `materials/exceptions-inbox.jsonl` | an export of the exceptions@ mailbox (41 messages, JSON Lines) |
| `credentials.example.json` | the demo API keys (fake) |
| `src/quillfield/` | the TMS API and its seeded data |

## Run it

From the repository root:

```bash
PYTHONPATH=capstone/quillfield/src uv run python -m quillfield serve        # http://127.0.0.1:8100
curl -s -H 'X-Api-Key: qf_demo_key_not_real_0001' 'http://127.0.0.1:8100/api/v1/shipments?per_page=5'
```

The data is built from a fixed seed every time the server starts, so ids and counts are stable, and
anything you write is gone after a restart. "Now" in Quillfield's world is **2026-12-01 18:00 UTC**. In
tests, run it in-process: `TestClient(quillfield.api.create_app())`.

## The API (as documented by Quillfield IT)

Base path `/api/v1`. JSON in and out. Times are UTC, ISO 8601 with `Z`.

**Auth.** Every request needs `X-Api-Key: <key>`. A missing or unknown key gets `401`.

**Rate limit.** 60 requests per minute per key. Every response carries `X-RateLimit-Limit` and
`X-RateLimit-Remaining`. Over the limit: `429` with `Retry-After`.

**Errors.** `{"error": {"code": "...", "message": "..."}}` with the right status (401, 404, 409, 422, 429).

| Method and path | What it does |
|---|---|
| `GET /api/v1/shipments?page=&per_page=&shipper_id=&status=` | shipments, ordered by PRO. `page` from 1, `per_page` 1 to 100 (default 25). Response: `{shipments, page, per_page, total, total_pages}` |
| `GET /api/v1/shipments/{pro}` | one shipment, with its current `status` (`booked`, `in_transit`, `out_for_delivery`, `delivered`, `exception`) |
| `GET /api/v1/shipments/{pro}/events` | the tracking events of one shipment: `{id, code, description, terminal, occurred_at, received_at, note}` |
| `GET /api/v1/exception-codes` | the exception codes the TMS accepts |
| `GET /api/v1/shippers` | the twelve shipper accounts |
| `POST /api/v1/shipments/{pro}/exceptions` | record an exception: body `{code, note, reported_by}`; header `Idempotency-Key` required. `201` with the new event; the same key again returns the first event |
| `GET /health` | liveness, no key needed |

A shipment: `pro`, `shipper_id`, `origin`, `destination`, `service` (`standard` or `guaranteed`), `pieces`,
`weight_kg`, `consignee`, `consignee_email`, `booked_at`, `promised_date` (the delivering terminal's local
date), `status`.

## Concepts in this project

**A deterministic world.** `world.build()` draws everything from one `random.Random(SEED)` and ends at a
fixed `SEED_END`, so two runs give byte-identical data and a lesson can say "QF4100217" and mean the same
shipment for everyone. Seeding a private `Random` (not the global one) keeps other code from shifting the
sequence.

**Received order is not event order.** Event ids follow the order the TMS *received* scans
(`world.build`, the final sort), and some terminals upload in a late batch. Any logic that means "latest"
must say latest by what: `Store.status` in `api.py` is where that choice is made.

**Fixed-window rate limiting.** `auth_and_rate_limit` in `api.py` counts requests per key in a 60-second
window held in a dict: O(1) per request, at the cost of allowing a burst of up to twice the limit across a
window boundary (a sliding window or token bucket smooths that out).

**Page-number pagination.** `list_shipments` slices a sorted list by `(page - 1) * per_page`. Simple, but
if rows are inserted while a client pages, rows shift between pages; cursor pagination (Helios, Part 3)
avoids that. A client should stop on an empty or short page, not only trust `total_pages`.

**Idempotency keys.** `report_exception` remembers each key with a hash of the request, so a retried write
returns the first result instead of creating a second exception. What must happen when the same key
arrives with a *different* body is a design decision worth testing.

**Injectable time.** `create_app(clock=..., now=...)` takes both clocks as arguments (dependency
injection), so tests drive the rate-limit window and new event times without sleeping.
