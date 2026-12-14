"""run_sync against the mock helpdesk, one harness fault at a time."""

from __future__ import annotations

import asyncio

import pytest
from fastapi import FastAPI
from mock_helpdesk import FakeClock, MockHelpdesk, make_tickets
from mock_helpdesk import create_app as create_mock
from ticket_sync.auth import AuthError
from ticket_sync.client import HelpdeskError, RetryPolicy
from ticket_sync.models import SchemaDriftError
from ticket_sync.store import TicketStore
from ticket_sync.sync import WATERMARK, run_sync


def duplicate_rows(store: TicketStore) -> int:
    return int(store.db.execute("SELECT COUNT(*) - COUNT(DISTINCT id) FROM tickets").fetchone()[0])


@pytest.mark.catches("last-page-dropped")
async def test_p03_sync_stores_every_ticket(mock_app: FastAPI, make_client, store: TicketStore) -> None:
    result = await run_sync(make_client(mock_app), store)  # 120 tickets: pages of 50, 50 and 20
    assert (result.fetched, result.inserted, store.count()) == (120, 120, 120)
    assert result.watermark == store.get_state(WATERMARK) == "2026-11-01T01:59:00Z"


@pytest.mark.catches("retry-duplicates")
async def test_p03_second_run_changes_nothing(make_client, clock: FakeClock, store: TicketStore) -> None:
    tickets = make_tickets(120)
    for t in tickets[60:]:  # a bulk update: 60 tickets share one updated_at, more than a page
        t["updated_at"] = tickets[-1]["updated_at"]
    client = make_client(create_mock(tickets, clock=clock.time, sleep=clock.sleep))
    await run_sync(client, store)
    second = await run_sync(client, store)
    assert duplicate_rows(store) == 0
    assert (second.inserted, second.updated) == (0, 0)
    assert second.unchanged == second.fetched  # the boundary tickets are read again, harmlessly


async def test_p03_slow_but_within_the_timeout(
    mock_app, mock: MockHelpdesk, make_client, store, clock
) -> None:
    mock.set_faults({"slow": 2000})
    result = await run_sync(make_client(mock_app), store)
    assert result.fetched == store.count() > 0
    assert clock.now - 1_800_000_000 >= 2.0  # the fake clock moved; no real waiting


async def test_p03_too_slow_times_out_loudly(make_client, store: TicketStore) -> None:
    app = create_mock(sleep=asyncio.sleep)  # real sleep: the client's timeout has to cut it short
    app.state.mock.set_faults({"slow": 5000})
    client = make_client(app, timeout=0.01, retry=RetryPolicy(max_retries=1))
    with pytest.raises(HelpdeskError, match="network_error"):
        await run_sync(client, store)
    assert store.count() == 0 and store.get_state(WATERMARK) is None


async def test_p03_rate_limited_sync_waits_and_finishes(mock_app, mock, make_client, store, clock) -> None:
    mock.set_faults({"rate_limited": 3, "refill_per_second": 0.5})
    result = await run_sync(make_client(mock_app, page_size=10), store)
    assert result.fetched == store.count() > 0
    assert clock.sleeps and set(clock.sleeps) == {2.0}  # every wait was the server's Retry-After


async def test_p03_unauthorized_stops_the_sync(mock_app, mock, make_client, store) -> None:
    mock.set_faults({"unauthorized": True})
    with pytest.raises(AuthError, match="unauthorized"):
        await run_sync(make_client(mock_app), store)
    assert store.count() == 0


@pytest.mark.catches("token-expires-mid-sync")
async def test_p03_sync_survives_token_expiry(mock_app, mock, make_client, store) -> None:
    mock.set_faults({"expire_token_after": 2})
    client = make_client(mock_app, page_size=10)
    result = await run_sync(client, store)
    assert result.fetched == store.count() > 0
    assert client.auth.fetch_count >= 3


async def test_p03_changed_schema_fails_loudly(mock_app, mock, make_client, store) -> None:
    mock.set_faults({"changed_schema": True})
    with pytest.raises(SchemaDriftError, match="requester_email"):
        await run_sync(make_client(mock_app), store)
    assert store.count() == 0 and store.get_state(WATERMARK) is None


async def test_p03_missing_page_fails_loudly(mock_app, mock, make_client, store) -> None:
    mock.set_faults({"missing_page": True})
    with pytest.raises(HelpdeskError) as caught:
        await run_sync(make_client(mock_app), store)
    assert caught.value.status == 404
    assert store.count() == 100  # pages 1 and 2 were written
    assert store.get_state(WATERMARK) is None  # but the run did not count as done


@pytest.mark.catches("retry-duplicates")
async def test_p03_rerun_after_a_failed_sync_does_not_duplicate(mock_app, mock, make_client, store) -> None:
    mock.set_faults({"missing_page": True})
    client = make_client(mock_app)
    with pytest.raises(HelpdeskError):
        await run_sync(client, store)
    mock.set_faults({"missing_page": False})
    await run_sync(client, store)
    assert duplicate_rows(store) == 0
