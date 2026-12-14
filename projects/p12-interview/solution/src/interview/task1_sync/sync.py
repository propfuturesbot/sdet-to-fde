"""The sync loop: resume from the checkpoint, fetch page by page, wait out rate limits, retry 503s.

Run it as often as you like: every page is an upsert plus a checkpoint in one transaction, so a second run
reads only what changed and a run after a crash picks up at the first page that was not stored.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from interview.task1_sync.api import Page, RateLimited, ServerError
from interview.task1_sync.store import PageResult, RecordStore


class RecordsSource(Protocol):
    def list_records(self, cursor: str | None = None, limit: int = 50) -> Page: ...


@dataclass(frozen=True)
class RetryPolicy:
    """Exponential backoff with full jitter: base, 2x base, 4x base ... capped, times a random 0-1."""

    attempts: int = 5
    base_seconds: float = 0.5
    cap_seconds: float = 8.0

    def delay(self, failure: int, jitter: float) -> float:
        return min(self.cap_seconds, self.base_seconds * 2.0 ** (failure - 1)) * jitter


@dataclass
class SyncReport:
    pages: int = 0
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    retries: int = 0
    rate_limit_waits: int = 0

    def add(self, result: PageResult) -> None:
        self.inserted += result.inserted
        self.updated += result.updated
        self.unchanged += result.unchanged


def sync(
    api: RecordsSource,
    store: RecordStore,
    *,
    sleep: Callable[[float], None],
    page_size: int = 50,
    retry: RetryPolicy = RetryPolicy(),
    jitter: Callable[[], float] = random.random,
) -> SyncReport:
    """Bring the store up to date with the API. O(n) requests and writes for n changed records."""
    report = SyncReport()
    cursor = store.cursor()
    while True:
        page = _fetch(api, cursor, page_size, sleep, retry, jitter, report)
        report.pages += 1
        if page.records and page.next_cursor:
            report.add(store.save_page(page.records, page.next_cursor))
        cursor = page.next_cursor
        if not page.has_more:
            return report


def _fetch(
    api: RecordsSource,
    cursor: str | None,
    page_size: int,
    sleep: Callable[[float], None],
    retry: RetryPolicy,
    jitter: Callable[[], float],
    report: SyncReport,
) -> Page:
    failures = 0
    while True:
        try:
            return api.list_records(cursor, page_size)
        except RateLimited as limited:
            # Not a failure: the server said when to come back, so wait exactly that long.
            report.rate_limit_waits += 1
            sleep(limited.retry_after)
        except ServerError:
            failures += 1
            if failures >= retry.attempts:
                raise
            report.retries += 1
            sleep(retry.delay(failures, jitter()))
