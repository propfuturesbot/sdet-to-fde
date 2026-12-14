"""The API the candidate syncs from, given as is: an in-memory fake of a vendor's records endpoint.

It behaves like a real API in the three ways the task is about: cursor pagination in (updated_at, id) order,
a fixed-window rate limit that answers with a Retry-After, and occasional 503s. Time comes from a FakeClock,
so a test that waits a minute takes no time at all.
"""

from __future__ import annotations

import base64
from collections.abc import Iterable
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Record:
    id: str
    email: str
    plan: str
    updated_at: str  # UTC, ISO 8601 with Z, so text order is time order


@dataclass(frozen=True)
class Page:
    records: tuple[Record, ...]
    next_cursor: str | None  # where the next request starts; also a valid checkpoint once stored
    has_more: bool


class RateLimited(Exception):
    """The 429: come back in `retry_after` seconds."""

    def __init__(self, retry_after: float) -> None:
        super().__init__(f"rate limited, retry after {retry_after:g}s")
        self.retry_after = retry_after


class ServerError(Exception):
    """A 503: transient, safe to retry because listing is a read."""


@dataclass
class FakeClock:
    now: float = 0.0
    slept: list[float] = field(default_factory=list)

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def encode_cursor(record: Record) -> str:
    return base64.urlsafe_b64encode(f"{record.updated_at}|{record.id}".encode()).decode()


def decode_cursor(cursor: str) -> tuple[str, str]:
    updated_at, record_id = base64.urlsafe_b64decode(cursor).decode().split("|", 1)
    return updated_at, record_id


class FakeRecordsApi:
    """GET /records?cursor=&limit= over a dict of records, with a rate limit and injectable 503s."""

    def __init__(
        self,
        records: Iterable[Record],
        *,
        clock: FakeClock,
        requests_per_window: int = 5,
        window_seconds: float = 10.0,
    ) -> None:
        self._records = {record.id: record for record in records}
        self._clock = clock
        self._limit = requests_per_window
        self._window = window_seconds
        self._window_start = clock.time()
        self._used = 0
        self._failures_left = 0
        self.pages_served = 0
        self.rate_limited = 0

    def put(self, record: Record) -> None:
        """A change on the vendor's side: a new record, or a new version of one."""
        self._records[record.id] = record

    def fail_next(self, count: int) -> None:
        """The next `count` requests answer 503."""
        self._failures_left = count

    def list_records(self, cursor: str | None = None, limit: int = 50) -> Page:
        self._take_request_slot()
        if self._failures_left:
            self._failures_left -= 1
            raise ServerError("503 service unavailable")
        after = decode_cursor(cursor) if cursor else ("", "")
        ordered = sorted(self._records.values(), key=lambda r: (r.updated_at, r.id))
        rest = [r for r in ordered if (r.updated_at, r.id) > after]
        page = tuple(rest[:limit])
        self.pages_served += 1
        next_cursor = encode_cursor(page[-1]) if page else cursor
        return Page(records=page, next_cursor=next_cursor, has_more=len(rest) > limit)

    def _take_request_slot(self) -> None:
        now = self._clock.time()
        if now - self._window_start >= self._window:
            self._window_start, self._used = now, 0
        if self._used >= self._limit:
            self.rate_limited += 1
            raise RateLimited(retry_after=self._window_start + self._window - now)
        self._used += 1
