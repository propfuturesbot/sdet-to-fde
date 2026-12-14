"""A mock of the Helios helpdesk, small enough to read in one sitting, with fault switches.

It implements only what the ticket sync talks to: POST /oauth/token, GET /api/v2/tickets (cursor pages),
GET /api/v2/tickets/{id}, POST /api/v2/tickets, plus a helper that sends signed webhooks. Faults are switched
with POST /_faults (JSON) and reset with DELETE /_faults:

    slow                 every API response waits this many milliseconds
    rate_limited         a token bucket of this many requests, refilled `refill_per_second`; empty -> 429
    unauthorized         every API request answers 401 unauthorized
    expire_token_after   a token answers 401 token_expired after this many requests
    forged_webhook       webhooks are signed with the wrong secret
    changed_schema       tickets carry `requester: {email}` instead of `requester_email` (schema drift)
    missing_page         the third page of a listing answers 404

Clock and sleep are injected: a test can rate-limit, wait out Retry-After and expire tokens in no real time.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import math
import secrets
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field, fields
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

CLIENT_ID = "mock-client"
CLIENT_SECRET = "mock-secret-not-real"
WEBHOOK_SECRET = "whsec_mock_not_real"
FORGED_SECRET = "whsec_forged"


@dataclass
class Faults:
    slow: int = 0
    rate_limited: int = 0
    refill_per_second: float = 1.0
    unauthorized: bool = False
    expire_token_after: int = 0
    forged_webhook: bool = False
    changed_schema: bool = False
    missing_page: bool = False


@dataclass
class TokenBucket:
    """Rate limiting in O(1) time and memory: a bucket holds up to `capacity` tokens and gains `rate` tokens
    per second. Each request takes one; an empty bucket means 429. Instead of a timer that adds tokens, the
    refill is computed when a request arrives, from the time elapsed since the last one."""

    capacity: float
    rate: float
    tokens: float
    updated: float

    def take(self, now: float) -> float:
        """Take a token; return 0 if allowed, else the seconds until the next token (the Retry-After)."""
        self.tokens = min(self.capacity, self.tokens + (now - self.updated) * self.rate)
        self.updated = now
        if self.tokens >= 1:
            self.tokens -= 1
            return 0.0
        return (1 - self.tokens) / self.rate


class MockError(Exception):
    def __init__(self, status: int, code: str, headers: dict[str, str] | None = None) -> None:
        super().__init__(code)
        self.status, self.code, self.headers = status, code, headers or {}


@dataclass
class MockHelpdesk:
    """All the mock's state. Tests reach it through `app.state.mock`."""

    tickets: list[dict[str, Any]]
    clock: Callable[[], float] = time.time
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    webhook_secret: str = WEBHOOK_SECRET
    faults: Faults = field(default_factory=Faults)
    token_uses: dict[str, int] = field(default_factory=dict)
    bucket: TokenBucket | None = None
    requests: int = 0

    def set_faults(self, values: dict[str, Any]) -> None:
        names = {f.name for f in fields(Faults)}
        unknown = set(values) - names
        if unknown:
            raise MockError(422, f"unknown fault: {', '.join(sorted(unknown))}")
        for name, value in values.items():
            setattr(self.faults, name, value)
        rate = self.faults.rate_limited
        self.bucket = TokenBucket(rate, self.faults.refill_per_second, rate, self.clock()) if rate else None

    async def guard(self, request: Request) -> None:
        """Every /api/v2 request passes here: faults first, then the Bearer token."""
        self.requests += 1
        if self.faults.slow:
            await self.sleep(self.faults.slow / 1000)
        if self.bucket and (wait := self.bucket.take(self.clock())):
            raise MockError(429, "rate_limited", {"Retry-After": str(math.ceil(wait))})
        if self.faults.unauthorized:
            raise MockError(401, "unauthorized")
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or token not in self.token_uses:
            raise MockError(401, "invalid_token")
        self.token_uses[token] += 1
        if self.faults.expire_token_after and self.token_uses[token] > self.faults.expire_token_after:
            del self.token_uses[token]
            raise MockError(401, "token_expired")

    def ticket_json(self, ticket: dict[str, Any]) -> dict[str, Any]:
        if not self.faults.changed_schema:
            return dict(ticket)
        data = {k: v for k, v in ticket.items() if k != "requester_email"}
        return {**data, "requester": {"email": ticket["requester_email"]}}

    def webhook(
        self, event_type: str, ticket: dict[str, Any], timestamp: int | None = None
    ) -> tuple[bytes, dict[str, str]]:
        """The raw body and headers of one webhook delivery, signed like Helios signs them."""
        event = {
            "id": "evt_" + secrets.token_hex(8),
            "type": event_type,
            "created_at": _now_iso(self.clock()),
        }
        raw = json.dumps({**event, "data": {"ticket": self.ticket_json(ticket)}}).encode()
        secret = FORGED_SECRET if self.faults.forged_webhook else self.webhook_secret
        t = int(self.clock()) if timestamp is None else timestamp
        digest = hmac.new(secret.encode(), f"{t}.".encode() + raw, hashlib.sha256).hexdigest()
        return raw, {"Content-Type": "application/json", "X-Helios-Signature": f"t={t},v1={digest}"}

    async def send_webhook(
        self,
        client: httpx.AsyncClient,
        url: str,
        event_type: str,
        ticket: dict[str, Any],
        timestamp: int | None = None,
    ) -> httpx.Response:
        raw, headers = self.webhook(event_type, ticket, timestamp)
        return await client.post(url, content=raw, headers=headers)


def make_tickets(count: int, *, start: datetime = datetime(2026, 11, 1, tzinfo=UTC)) -> list[dict[str, Any]]:
    """`count` fake tickets, one minute apart, ids from 10001. Deterministic: the same call, the same data."""
    statuses, priorities = ("open", "pending", "solved", "closed"), ("low", "normal", "high")
    tickets = []
    for n in range(count):
        at = _iso(start + timedelta(minutes=n))
        tickets.append(
            {
                "id": 10001 + n,
                "account_id": f"acc_{n % 7 + 1:04d}",
                "subject": f"Mock ticket {n + 1}",
                "body": "Hello, this is a mock ticket.",
                "status": statuses[n % 4],
                "priority": priorities[n % 3],
                "channel": ("email", "web")[n % 2],
                "requester_email": f"user{n + 1}@example.test",
                "language": "en",
                "tags": ["mock"],
                "created_at": at,
                "updated_at": at,
            }
        )
    return tickets


def create_app(
    tickets: list[dict[str, Any]] | None = None,
    *,
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> FastAPI:
    app = FastAPI(title="Mock helpdesk")
    mock = MockHelpdesk(tickets=make_tickets(120) if tickets is None else tickets, clock=clock, sleep=sleep)
    app.state.mock = mock

    @app.exception_handler(MockError)
    async def _error(request: Request, exc: MockError) -> JSONResponse:
        body = {"error": {"code": exc.code, "message": exc.code.replace("_", " ")}}
        return JSONResponse(body, status_code=exc.status, headers=exc.headers)

    @app.post("/oauth/token")
    async def token(request: Request) -> dict[str, Any]:
        form = await request.form()
        if (form.get("client_id"), form.get("client_secret")) != (CLIENT_ID, CLIENT_SECRET):
            raise MockError(401, "invalid_client")
        access_token = "mock_" + secrets.token_hex(8)
        mock.token_uses[access_token] = 0
        return {"access_token": access_token, "token_type": "bearer", "expires_in": 3600}

    @app.get("/api/v2/tickets")
    async def list_tickets(
        request: Request, limit: int = 50, cursor: str | None = None, updated_since: str | None = None
    ) -> dict[str, Any]:
        await mock.guard(request)
        offset, page = _decode(cursor) if cursor else (0, 1)
        if mock.faults.missing_page and page == 3:
            raise MockError(404, "not_found")
        rows = sorted(mock.tickets, key=lambda t: (t["updated_at"], t["id"]))
        if updated_since:
            rows = [t for t in rows if t["updated_at"] >= _iso(datetime.fromisoformat(updated_since))]
        chunk = rows[offset : offset + limit]
        more = offset + limit < len(rows)
        return {
            "tickets": [mock.ticket_json(t) for t in chunk],
            "next_cursor": _encode(offset + limit, page + 1) if more else None,
        }

    @app.get("/api/v2/tickets/{ticket_id}")
    async def get_ticket(request: Request, ticket_id: int) -> dict[str, Any]:
        await mock.guard(request)
        for ticket in mock.tickets:
            if ticket["id"] == ticket_id:
                return mock.ticket_json(ticket)
        raise MockError(404, "not_found")

    @app.post("/api/v2/tickets", status_code=201)
    async def create_ticket(request: Request, body: dict[str, Any]) -> dict[str, Any]:
        await mock.guard(request)
        missing = {"account_id", "subject", "body", "requester_email"} - set(body)
        if missing:
            raise MockError(422, f"missing_{'_'.join(sorted(missing))}")
        now = _now_iso(mock.clock())
        defaults = {"status": "open", "priority": "normal", "channel": "web", "language": "en", "tags": []}
        next_id = max((t["id"] for t in mock.tickets), default=10000) + 1
        ticket = {**defaults, **body, "id": next_id, "created_at": now, "updated_at": now}
        mock.tickets.append(ticket)
        return mock.ticket_json(ticket)

    @app.get("/_faults")
    async def get_faults() -> dict[str, Any]:
        return asdict(mock.faults)

    @app.post("/_faults")
    async def set_faults(values: dict[str, Any]) -> dict[str, Any]:
        mock.set_faults(values)
        return asdict(mock.faults)

    @app.delete("/_faults")
    async def reset_faults() -> dict[str, Any]:
        mock.set_faults(asdict(Faults()))
        return asdict(mock.faults)

    return app


# Cursors are opaque to clients. Here they hold an offset, which is fine for a fixed in-memory list; Helios's
# real cursors hold the last (updated_at, id) seen, which stays correct while tickets change underneath.
def _encode(offset: int, page: int) -> str:
    return base64.urlsafe_b64encode(json.dumps([offset, page]).encode()).decode()


def _decode(cursor: str) -> tuple[int, int]:
    try:
        offset, page = json.loads(base64.urlsafe_b64decode(cursor))
        return int(offset), int(page)
    except ValueError as exc:
        raise MockError(400, "invalid_cursor") from exc


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _now_iso(timestamp: float) -> str:
    return _iso(datetime.fromtimestamp(timestamp, UTC))
