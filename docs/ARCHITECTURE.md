# Architecture

## The pieces

| Path | What it is | Who writes it |
|---|---|---|
| `helios/` | **Helios Support**, the fictional customer: everything the student integrates with | the course |
| `projects/pNN-*/` | the ten projects, each with `starter/`, `solution/` and `tests/` | the student, guided |
| `testkit/` | the twelve test tools, finished, for reference | the student, guided |
| `capstone/` | the second customer (a logistics company) for Part 11 | the course |
| `course/` | outline, lesson notes, quizzes, role plays | the course |

Python 3.12, one uv workspace. `make up` runs everything in Docker; `make dev` runs Helios locally with uv.

## Helios Support

Helios Support sells a help-desk product to businesses. Its own support team answers questions from those
businesses' end users. Everything below is one FastAPI app (`helios`), one process, port 8000.

### Data (deterministic seed)

`helios seed` writes the same data every time (Faker with a fixed seed), so lessons and tests can name real ids.

- **accounts** (Helios's customers): `id` (`acc_0001`…), `name`, `plan` (`starter|team|business`), `region`
  (`us|eu|apac`), `timezone` (IANA), `created_at`. About 60 accounts.
- **tickets**: `id` (int, from 10001), `account_id`, `subject`, `body`, `status` (`open|pending|solved|closed`),
  `priority` (`low|normal|high|urgent`), `channel` (`email|chat|web|phone`), `requester_email`, `language`
  (mostly `en`; some `es`, `de`, `fr`, `pt`), `tags` (list), `created_at`, `updated_at` (UTC, ISO 8601 with `Z`).
  About 2,500 tickets over the last 120 days. Some bodies contain personal data (emails, phone numbers, order ids).
- **orders** (for the agent, Part 7): `id` (`ord_100001`…), `account_id`, `customer_email`, `items`, `total_cents`,
  `currency`, `status` (`paid|shipped|delivered|refunded|partially_refunded`), `created_at`.
- **refunds**: `id`, `order_id`, `amount_cents`, `reason`, `idempotency_key` (unique), `created_at`.
- **billing** (Part 4) lives in its **own database** (`billing.db`, and the same schema in Postgres under Docker): a
  billing system that counts billable tickets per account per day. It deliberately disagrees with the helpdesk:
  it buckets days in the account's **local time zone** (tickets near midnight UTC move day), and it knows three
  accounts **twice under different ids** (`acc_0007` and `cus_9107` are the same company), the seeded bugs of
  project 4.

### HTTP API (`/api/v2`)

- `POST /oauth/token`: OAuth 2 client-credentials (`client_id`, `client_secret` from `helios/credentials.example.json`).
  Returns `access_token`, `token_type: bearer`, `expires_in` (seconds, `HELIOS_TOKEN_TTL`, default 900).
- `GET /api/v2/tickets`: Bearer token required. Pagination by **cursor**: `?limit=` (1–100, default 50),
  `?cursor=` (opaque), `?updated_since=` (ISO 8601), `?status=`, `?account_id=`. Response
  `{ "tickets": [...], "next_cursor": "..." | null }`. Ordered by `updated_at, id`.
- `GET /api/v2/tickets/{id}`, `POST /api/v2/tickets`, `PATCH /api/v2/tickets/{id}`.
- `GET /api/v2/accounts`, `GET /api/v2/accounts/{id}`.
- `GET /api/v2/orders/{id}`, `GET /api/v2/orders?customer_email=`, `POST /api/v2/refunds` with an
  `Idempotency-Key` header (same key + same body → the same refund, never a second one; same key + different
  body → 409).
- **Rate limit**: 120 requests per minute per client by default. Every response carries `X-RateLimit-Limit`,
  `X-RateLimit-Remaining`, `X-RateLimit-Reset`; over the limit → 429 with `Retry-After` (seconds).
- **Webhooks**: `POST /api/v2/webhooks {url, events}` registers a receiver. On ticket create/update Helios POSTs
  `{id, type: "ticket.created"|"ticket.updated", created_at, data: {ticket}}` with header
  `X-Helios-Signature: t=<unix>,v1=<hex hmac-sha256 of "<t>.<raw body>">` using the webhook's `secret`
  (returned once on registration). Delivery is at-least-once (retries on non-2xx).
- Errors: JSON `{ "error": { "code": "...", "message": "..." } }` with the right status (400, 401, 403, 404,
  409, 422, 429, 500, 503).

### Fault switches (the course's seeded problems on the server side)

`POST /_admin/faults` (no auth, local only) or `helios faults set name=value`. `GET /_admin/faults` lists them,
`DELETE /_admin/faults` resets. Every fault is off by default.

| Fault | Effect |
|---|---|
| `latency_ms` | every API response waits this long |
| `error_rate` | this share of requests answer 503 |
| `rate_limit_per_minute` | overrides the rate limit (set low to force 429s) |
| `token_ttl_seconds` | overrides the token lifetime (set to a few seconds to expire mid-sync) |
| `unauthorized` | every request answers 401 |
| `schema_v3` | tickets come back with `requester` as an object instead of `requester_email` (schema drift) |
| `missing_page` | the third page of a ticket listing answers 404 |
| `duplicate_webhooks` | each webhook is delivered twice |
| `forge_webhooks` | webhooks are signed with the wrong secret |
| `out_of_order_webhooks` | `ticket.updated` can arrive before `ticket.created` |

### Web screens (server-rendered, no build step)

- `/console`: the support agents' console: inbox, ticket view, account view. Designed with the course's
  Impeccable pass (no generic AI look).
- `/help`: the public help centre (HTML articles). `/help/files/*.pdf`: the policy PDFs (tables included).
  Some articles are stale or contradict each other on purpose (Part 6).

### Help centre corpus (`helios/src/helios/help_centre/`)

About 40 HTML articles and 6 PDFs about the Helios product: setup, SSO, billing, refunds, SLAs, data retention,
integrations, troubleshooting. Seeded problems for Part 6: a pricing table in a PDF that naive parsers flatten,
two articles that disagree on the refund window (14 vs 30 days; the newer one is right), one article older
than a policy change, and questions in the eval set that the corpus cannot answer.

## Code quality bar (owner's rule)

- Clean, concise, idiomatic, obviously correct code: small functions, clear names, type hints, no dead code, no
  over-engineering, no "slop". Everything compiles (ruff + mypy clean) and runs; every lesson's code is green.
- Each project teaches by example the fundamentals a strong engineer uses, where they fit naturally:
  **DSA** (hash maps, sets, sorting vs heaps, two pointers, graphs, Big-O), **low-level design** (single
  responsibility, interfaces via `typing.Protocol`, strategy, repository, dependency injection, dataclasses,
  immutability) and **system design** (pagination, idempotency, retries with backoff and jitter, rate limiting,
  at-least-once delivery, caching, queues, source of truth, observability).
- Every project README has a **"Concepts in this project"** section: each concept in two to four plain sentences,
  pointing at the exact line of code that shows it, with its Big-O where relevant. Docstrings explain why, not what.

## Conventions

- Python 3.12, FastAPI, SQLAlchemy 2, Pydantic 2, httpx, pytest. Type hints everywhere; `ruff` and `mypy` clean.
- Times are UTC in storage and on the wire, ISO 8601 with `Z`.
- Ids and seeded values are stable across runs; tests and lessons may name them.
- Every module has tests; `make check` runs lint, types and tests for the whole repo.
- No network calls in tests (the LLM is replayed from recorded answers; HTTP is in-process).
- No personal data, real company names or secrets anywhere. Example credentials are fake and live in
  `*.example.json`.
- Third-party code or data is used only under a permissive licence (MIT, BSD, Apache-2.0, ISC, CC0, CC-BY) and
  credited in `THIRD_PARTY_NOTICES.md`.
