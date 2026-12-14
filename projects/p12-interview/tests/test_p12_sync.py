"""Task 1: the sync is complete, idempotent, resumable, and polite to a rate-limited API."""

from __future__ import annotations

import pytest
from interview.task1_sync.api import FakeClock, FakeRecordsApi, Page, Record, ServerError
from interview.task1_sync.store import RecordStore
from interview.task1_sync.sync import RetryPolicy, SyncReport, sync


def records(count: int) -> list[Record]:
    return [
        Record(f"r{i:04d}", f"user{i}@example.com", "team", f"2026-11-01T00:{i // 60:02d}:{i % 60:02d}Z")
        for i in range(count)
    ]


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def store() -> RecordStore:
    return RecordStore()


def run(api: FakeRecordsApi | CrashAfter, store: RecordStore, clock: FakeClock) -> SyncReport:
    return sync(api, store, sleep=clock.sleep, page_size=50, jitter=lambda: 1.0)


class CrashAfter:
    """Wraps the API and dies with a 503 storm after `pages` good pages, like a deploy mid-sync."""

    def __init__(self, api: FakeRecordsApi, pages: int) -> None:
        self.api, self.pages_left = api, pages

    def list_records(self, cursor: str | None = None, limit: int = 50) -> Page:
        if self.pages_left == 0:
            raise ServerError("503")
        self.pages_left -= 1
        return self.api.list_records(cursor, limit)


def test_p12_sync_copies_every_record_across_pages(store: RecordStore, clock: FakeClock) -> None:
    api = FakeRecordsApi(records(130), clock=clock, requests_per_window=100)
    report = run(api, store, clock)
    assert (report.pages, report.inserted, store.count()) == (3, 130, 130)
    assert store.get("r0129") == records(130)[-1]


def test_p12_sync_twice_leaves_the_store_unchanged(store: RecordStore, clock: FakeClock) -> None:
    api = FakeRecordsApi(records(130), clock=clock, requests_per_window=100)
    run(api, store, clock)
    second = run(api, store, clock)
    assert (second.inserted, second.updated, store.count()) == (0, 0, 130)


@pytest.mark.catches("updates-ignored")
def test_p12_sync_picks_up_a_changed_record(store: RecordStore, clock: FakeClock) -> None:
    api = FakeRecordsApi(records(10), clock=clock)
    run(api, store, clock)
    api.put(Record("r0003", "new@example.com", "business", "2026-12-01T00:00:00Z"))
    report = run(api, store, clock)
    assert report.updated == 1
    assert store.get("r0003") == Record("r0003", "new@example.com", "business", "2026-12-01T00:00:00Z")


def test_p12_sync_an_older_version_never_overwrites_a_newer_one(store: RecordStore) -> None:
    newer = Record("r1", "new@example.com", "team", "2026-12-02T00:00:00Z")
    older = Record("r1", "old@example.com", "team", "2026-12-01T00:00:00Z")
    store.save_page([newer], "c1")
    result = store.save_page([older], "c2")
    assert (result.unchanged, store.get("r1")) == (1, newer)


@pytest.mark.catches("no-resume")
def test_p12_sync_second_run_reads_only_what_changed(store: RecordStore, clock: FakeClock) -> None:
    api = FakeRecordsApi(records(130), clock=clock, requests_per_window=100)
    run(api, store, clock)
    api.put(Record("r0000", "moved@example.com", "team", "2026-12-01T00:00:00Z"))
    served_before = api.pages_served
    report = run(api, store, clock)
    assert (api.pages_served - served_before, report.unchanged + report.updated) == (1, 1)


@pytest.mark.catches("no-resume")
def test_p12_sync_resumes_after_a_crash_without_rereading(store: RecordStore, clock: FakeClock) -> None:
    api = FakeRecordsApi(records(130), clock=clock, requests_per_window=100)
    with pytest.raises(ServerError):
        run(CrashAfter(api, pages=2), store, clock)
    assert store.count() == 100
    report = run(api, store, clock)
    assert (report.pages, report.inserted, report.unchanged, store.count()) == (1, 30, 0, 130)


@pytest.mark.catches("rate-limit-ignored")
def test_p12_sync_waits_out_a_429_for_exactly_retry_after(store: RecordStore, clock: FakeClock) -> None:
    # Two requests at t=0 use the window; the third is refused until it resets at t=10.
    api = FakeRecordsApi(records(130), clock=clock, requests_per_window=2, window_seconds=10)
    report = run(api, store, clock)
    assert (store.count(), report.rate_limit_waits, api.rate_limited) == (130, 1, 1)
    assert clock.slept == [10.0]


def test_p12_sync_retries_a_503_with_growing_waits(store: RecordStore, clock: FakeClock) -> None:
    api = FakeRecordsApi(records(10), clock=clock)
    api.fail_next(3)
    report = run(api, store, clock)
    assert (report.retries, store.count()) == (3, 10)
    assert clock.slept == [0.5, 1.0, 2.0]


def test_p12_sync_gives_up_after_the_last_attempt_and_stores_nothing(
    store: RecordStore, clock: FakeClock
) -> None:
    api = FakeRecordsApi(records(10), clock=clock)
    api.fail_next(5)
    with pytest.raises(ServerError):
        run(api, store, clock)
    assert (store.count(), store.cursor()) == (0, None)


def test_p12_sync_backoff_is_capped() -> None:
    policy = RetryPolicy(base_seconds=0.5, cap_seconds=8.0)
    assert [policy.delay(n, 1.0) for n in (1, 2, 3, 4, 5, 10)] == [0.5, 1.0, 2.0, 4.0, 8.0, 8.0]
    assert policy.delay(10, 0.25) == 2.0
