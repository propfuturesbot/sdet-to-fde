"""HelpdeskClient: the async client for the Helios API (/oauth/token, /api/v2/tickets).

Everything that touches the outside world is injected: the httpx `transport` (tests pass an in-process ASGI
app or an httpx.MockTransport), the `sleep` used between retries and the `clock` used for token expiry. That
is what lets the tests run hundreds of retries and token expiries in milliseconds, with no network.

What the client promises its callers:
- every page of a listing is read, following `next_cursor` until it is null;
- 429, 502/503/504, timeouts and network errors are retried (RetryPolicy), honouring Retry-After;
- a 401 `token_expired` fetches a new token and retries that request once;
- anything else (404, 422, a ticket in an unknown shape) raises at once: a sync that stops loudly is better
  than one that skips data quietly.
"""

from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Self

import httpx

from ticket_sync.auth import AuthError, TokenProvider
from ticket_sync.models import Ticket, iso, parse_ticket

log = logging.getLogger(__name__)

RETRYABLE_STATUS = {429, 502, 503, 504}
Sleep = Callable[[float], Awaitable[None]]


class HelpdeskError(Exception):
    """Helios answered with an error we do not retry (or kept failing after every retry)."""

    def __init__(self, status: int | None, code: str, message: str) -> None:
        super().__init__(f"{status or 'no response'} {code}: {message}")
        self.status = status
        self.code = code

    @classmethod
    def from_response(cls, response: httpx.Response) -> HelpdeskError:
        code, message = _error(response)
        request = response.request
        return cls(response.status_code, code, f"{message} ({request.method} {request.url})")


@dataclass(frozen=True)
class RetryPolicy:
    """When and how long to wait before trying again (a strategy object: swap it to change the behaviour).

    Exponential backoff doubles the wait after each failure, so a struggling server gets room to recover.
    Jitter randomises half of each wait, so a hundred clients that failed together do not all come back in
    the same instant and knock the server over again. A Retry-After header beats our own guess: the server
    knows when its rate-limit window resets.
    """

    max_retries: int = 5
    base_delay: float = 0.5
    max_delay: float = 30.0
    max_retry_after: float = 120.0
    jitter: Callable[[], float] = field(default=random.random)

    def backoff(self, attempt: int) -> float:
        ceiling = min(self.max_delay, self.base_delay * 2**attempt)
        return ceiling / 2 + self.jitter() * ceiling / 2

    def delay(self, attempt: int, response: httpx.Response | None = None) -> float:
        retry_after = response.headers.get("Retry-After") if response is not None else None
        if retry_after is not None and retry_after.isdigit():
            return min(float(retry_after), self.max_retry_after)
        return self.backoff(attempt)


@dataclass(frozen=True)
class TicketPage:
    tickets: list[Ticket]
    next_cursor: str | None


class HelpdeskClient:
    def __init__(
        self,
        base_url: str,
        client_id: str,
        client_secret: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 10.0,
        retry: RetryPolicy | None = None,
        max_concurrency: int = 4,
        page_size: int = 100,
        sleep: Sleep = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._http = httpx.AsyncClient(base_url=base_url, transport=transport, timeout=timeout)
        self.auth = TokenProvider(self._http, client_id, client_secret, clock=clock)
        self._timeout = timeout
        self._retry = retry or RetryPolicy()
        # Caps requests in flight at once: concurrency speeds up independent fetches, the cap keeps us
        # inside Helios's rate limit instead of earning a burst of 429s.
        self._slots = asyncio.Semaphore(max_concurrency)
        self._page_size = page_size
        self._sleep = sleep

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._http.aclose()

    # ------------------------------------------------------------ tickets

    async def list_tickets_page(
        self, *, cursor: str | None = None, updated_since: datetime | None = None, limit: int | None = None
    ) -> TicketPage:
        """One page. The whole page is validated before any of it is returned (all or nothing)."""
        params: dict[str, Any] = {"limit": limit or self._page_size}
        if cursor:
            params["cursor"] = cursor
        if updated_since:
            params["updated_since"] = iso(updated_since)
        body = (await self._request("GET", "/api/v2/tickets", params=params)).json()
        return TicketPage([parse_ticket(t) for t in body["tickets"]], body["next_cursor"])

    async def iter_pages(self, *, updated_since: datetime | None = None) -> AsyncIterator[list[Ticket]]:
        """Every page, oldest change first.

        Cursor pagination, not page numbers: the cursor says "after (updated_at, id) X", so a ticket that is
        created or updated while we read cannot shift the later pages and make us skip or repeat a row, as
        `?page=7` (an offset) would. Cursors also cost the server O(log n) per page instead of O(offset).
        """
        cursor: str | None = None
        while True:
            page = await self.list_tickets_page(cursor=cursor, updated_since=updated_since)
            yield page.tickets
            if page.next_cursor is None:
                return
            cursor = page.next_cursor

    async def list_tickets(self, *, updated_since: datetime | None = None) -> AsyncIterator[Ticket]:
        async for page in self.iter_pages(updated_since=updated_since):
            for ticket in page:
                yield ticket

    async def get_ticket(self, ticket_id: int) -> Ticket:
        return parse_ticket((await self._request("GET", f"/api/v2/tickets/{ticket_id}")).json())

    async def get_tickets(self, ticket_ids: Iterable[int]) -> list[Ticket]:
        """Fetch many tickets concurrently; the semaphore in `_request` limits how many are in flight."""
        return list(await asyncio.gather(*(self.get_ticket(i) for i in ticket_ids)))

    async def create_ticket(self, data: dict[str, Any]) -> Ticket:
        """POST is not idempotent at Helios (tickets take no Idempotency-Key), so only failures where the
        request certainly did not create anything are retried: a 429, or a connection that never opened."""
        response = await self._request("POST", "/api/v2/tickets", json=data, idempotent=False)
        return parse_ticket(response.json())

    # ------------------------------------------------------------ plumbing

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: Any = None,
        idempotent: bool = True,
    ) -> httpx.Response:
        attempt = 0
        refreshed = False
        while True:
            token = await self.auth.get_token()
            response: httpx.Response | None = None
            try:
                async with self._slots, asyncio.timeout(self._timeout):
                    response = await self._http.request(
                        method, path, params=params, json=json, headers={"Authorization": f"Bearer {token}"}
                    )
            except (httpx.TransportError, TimeoutError) as exc:
                never_sent = isinstance(exc, httpx.ConnectError | httpx.ConnectTimeout)
                if attempt >= self._retry.max_retries or not (idempotent or never_sent):
                    raise HelpdeskError(None, "network_error", f"{method} {path}: {exc!r}") from exc
                log.warning("%s %s failed (%r); retry %d", method, path, exc, attempt + 1)
            else:
                if response.status_code == 401:
                    code, message = _error(response)
                    if code == "token_expired" and not refreshed:
                        log.info("token expired on %s %s; new token, retrying once", method, path)
                        self.auth.invalidate(token)
                        refreshed = True
                        continue
                    raise AuthError(f"Helios answered 401 {code}: {message}")
                status = response.status_code
                if not (status == 429 or (idempotent and status in RETRYABLE_STATUS)):
                    if response.is_error:
                        raise HelpdeskError.from_response(response)
                    return response
                if attempt >= self._retry.max_retries:
                    raise HelpdeskError.from_response(response)
                log.warning("%s %s answered %d; retry %d", method, path, response.status_code, attempt + 1)
            await self._sleep(self._retry.delay(attempt, response))
            attempt += 1


def _error(response: httpx.Response) -> tuple[str, str]:
    """(code, message) from Helios's `{"error": {"code", "message"}}`, or something readable if not JSON."""
    try:
        error = response.json()["error"]
        return str(error["code"]), str(error["message"])
    except (ValueError, KeyError, TypeError):
        return f"http_{response.status_code}", response.text[:200]
