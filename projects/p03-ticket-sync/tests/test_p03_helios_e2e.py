"""End to end against the real Helios app, in-process: 2,500 seeded tickets, then Helios's own fault switches.

Helios runs on the same FakeClock as the client, so rate-limit windows, token lifetimes and webhook timestamps
all move only when the test (or a Retry-After) says so.
"""

from __future__ import annotations

import httpx
import pytest
from fastapi import FastAPI
from mock_helpdesk import FakeClock
from ticket_sync.auth import AuthError
from ticket_sync.client import HelpdeskError
from ticket_sync.models import SchemaDriftError
from ticket_sync.service import create_app
from ticket_sync.store import TicketStore
from ticket_sync.sync import WATERMARK, run_sync

SEEDED = 2500


class Ticking(httpx.AsyncBaseTransport):
    """Moves the clock forward before every request, as if each one took `seconds`."""

    def __init__(self, app: FastAPI, clock: FakeClock, seconds: float) -> None:
        self.inner, self.clock, self.seconds = httpx.ASGITransport(app=app), clock, seconds

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.clock.now += self.seconds
        return await self.inner.handle_async_request(request)


def faults(helios: FastAPI, **values: object) -> None:
    helios.state.faults.update(values)


def duplicate_rows(store: TicketStore) -> int:
    return int(store.db.execute("SELECT COUNT(*) - COUNT(DISTINCT id) FROM tickets").fetchone()[0])


@pytest.mark.catches("last-page-dropped")
async def test_p03_helios_full_sync_then_a_second_run(
    helios: FastAPI, make_client, store: TicketStore
) -> None:
    client = make_client(helios, helios=True, page_size=50)
    first = await run_sync(client, store)
    assert (first.fetched, first.inserted, store.count()) == (SEEDED, SEEDED, SEEDED)
    assert first.watermark == "2026-12-01T17:54:00Z"
    second = await run_sync(client, store)
    assert second.since == first.watermark
    assert (second.inserted, second.updated, store.count()) == (0, 0, SEEDED)


@pytest.mark.catches("last-page-dropped")
async def test_p03_helios_incremental_sync_picks_up_an_edit(helios: FastAPI, make_client, store) -> None:
    client = make_client(helios, helios=True, page_size=100)
    await run_sync(client, store)
    token = await client.auth.get_token()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=helios), base_url="http://h.test") as http:
        edit = await http.patch(
            "/api/v2/tickets/10042", json={"status": "closed"}, headers={"Authorization": f"Bearer {token}"}
        )
    assert edit.status_code == 200
    result = await run_sync(client, store)
    assert (result.fetched, result.updated) == (2, 1)  # the boundary ticket again, and the edit
    assert store.get(10042).status == "closed"


@pytest.mark.catches("token-expires-mid-sync")
async def test_p03_helios_token_expires_mid_sync(helios: FastAPI, make_client, clock, store) -> None:
    faults(helios, token_ttl_seconds=30)
    client = make_client(Ticking(helios, clock, 5), helios=True, page_size=100)  # a token lasts ~6 requests
    result = await run_sync(client, store)
    assert result.fetched == store.count() > 0
    assert client.auth.fetch_count >= 3


async def test_p03_helios_rate_limit_is_waited_out(helios: FastAPI, make_client, clock, store) -> None:
    faults(helios, rate_limit_per_minute=10)
    result = await run_sync(make_client(helios, helios=True, page_size=100), store)
    assert result.fetched == store.count() > 0
    assert clock.sleeps and all(0 < s <= 60 for s in clock.sleeps)  # Retry-After, never our own guess


async def test_p03_helios_503s_are_retried(helios: FastAPI, make_client, clock, store) -> None:
    faults(helios, error_rate=0.3)
    result = await run_sync(make_client(helios, helios=True, page_size=100), store)
    assert result.fetched == store.count() > 0
    assert clock.sleeps


async def test_p03_helios_schema_v3_fails_loudly(helios: FastAPI, make_client, store) -> None:
    faults(helios, schema_v3=True)
    with pytest.raises(SchemaDriftError, match="requester_email: Field required"):
        await run_sync(make_client(helios, helios=True), store)
    assert store.count() == 0


async def test_p03_helios_unauthorized_fails_loudly(helios: FastAPI, make_client, store) -> None:
    faults(helios, unauthorized=True)
    with pytest.raises(AuthError):
        await run_sync(make_client(helios, helios=True), store)


@pytest.mark.catches("retry-duplicates")
async def test_p03_helios_missing_page_then_a_clean_rerun(helios: FastAPI, make_client, store) -> None:
    faults(helios, missing_page=True)
    client = make_client(helios, helios=True, page_size=100)
    with pytest.raises(HelpdeskError) as caught:
        await run_sync(client, store)
    assert caught.value.status == 404 and store.count() == 200
    assert store.get_state(WATERMARK) is None
    faults(helios, missing_page=False)
    await run_sync(client, store)
    assert duplicate_rows(store) == 0


async def connect_webhooks(helios: FastAPI, client, store: TicketStore, clock: FakeClock) -> None:
    """Register a webhook at Helios, build our service with the secret Helios returns, and route Helios's
    deliveries to that service in-process."""
    token = await client.auth.get_token()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=helios), base_url="http://h.test") as http:
        response = await http.post(
            "/api/v2/webhooks",
            json={"url": "http://svc.test/webhooks/helios", "events": ["ticket.*"]},
            headers={"Authorization": f"Bearer {token}"},
        )
    secret = response.json()["secret"]
    service = create_app(store=store, client_factory=lambda: client, webhook_secret=secret, clock=clock.time)
    helios.state.api.webhook_transport = httpx.ASGITransport(app=service)


NEW_TICKET = {
    "account_id": "acc_0001",
    "subject": "Webhook",
    "body": "Hi",
    "requester_email": "w@example.test",
}


@pytest.mark.catches("retry-duplicates")
async def test_p03_helios_webhooks_duplicated_and_out_of_order(
    helios: FastAPI, make_client, clock, store
) -> None:
    client = make_client(helios, helios=True)
    await connect_webhooks(helios, client, store, clock)
    faults(helios, duplicate_webhooks=True, out_of_order_webhooks=True)
    created = await client.create_ticket(NEW_TICKET)  # ticket.created is held back by the fault
    clock.now += 60
    token = await client.auth.get_token()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=helios), base_url="http://h.test") as http:
        await http.patch(
            f"/api/v2/tickets/{created.id}",
            json={"status": "solved"},
            headers={"Authorization": f"Bearer {token}"},
        )
    # Delivered: updated, updated, created, created. One row, and the late ticket.created did not win.
    assert store.count() == 1
    stored = store.get(created.id)
    assert stored is not None and stored.status == "solved"


async def test_p03_helios_forged_webhooks_are_rejected(helios: FastAPI, make_client, clock, store) -> None:
    client = make_client(helios, helios=True)
    await connect_webhooks(helios, client, store, clock)
    genuine = await client.create_ticket(NEW_TICKET)
    faults(helios, forge_webhooks=True)
    forged = await client.create_ticket(NEW_TICKET)
    assert store.get(genuine.id) is not None  # delivery works...
    assert store.get(forged.id) is None  # ...and the forged copy was refused
