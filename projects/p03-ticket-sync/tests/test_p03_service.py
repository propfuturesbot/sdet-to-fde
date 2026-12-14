"""The service's HTTP API (GET /tickets, POST /sync) and the Helios webhook receiver."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI
from mock_helpdesk import WEBHOOK_SECRET, FakeClock, MockHelpdesk
from ticket_sync.service import create_app
from ticket_sync.store import TicketStore

HOOK = "/webhooks/helios"


@pytest.fixture
def service(mock_app: FastAPI, make_client, store: TicketStore, clock: FakeClock) -> FastAPI:
    return create_app(
        store=store,
        client_factory=lambda: make_client(mock_app),
        webhook_secret=WEBHOOK_SECRET,
        clock=clock.time,
    )


@pytest.fixture
async def http(service: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=service), base_url="http://svc.test") as c:
        yield c


async def test_p03_sync_then_read_tickets(http: httpx.AsyncClient) -> None:
    result = (await http.post("/sync")).json()
    assert set(result) == {"fetched", "inserted", "updated", "unchanged", "stale", "since", "watermark"}
    assert result["fetched"] == result["inserted"] > 0
    open_tickets = (await http.get("/tickets", params={"status": "open", "limit": 500})).json()["tickets"]
    assert open_tickets and {t["status"] for t in open_tickets} == {"open"}
    assert (await http.get("/tickets/10001")).json()["id"] == 10001
    missing = await http.get("/tickets/1")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"
    assert (await http.get("/tickets", params={"status": "archived"})).status_code == 422


async def test_p03_a_failed_sync_answers_502(http: httpx.AsyncClient, mock: MockHelpdesk) -> None:
    mock.set_faults({"unauthorized": True})
    response = await http.post("/sync")
    assert response.status_code == 502
    assert "unauthorized" in response.json()["error"]["message"]


# ---------------------------------------------------------------- webhooks


async def test_p03_webhook_with_a_valid_signature_is_applied(http, mock: MockHelpdesk, store) -> None:
    response = await mock.send_webhook(http, HOOK, "ticket.created", mock.tickets[0])
    assert response.status_code == 200 and response.json()["result"] == "inserted"
    assert store.get(10001) is not None


async def test_p03_forged_webhook_is_rejected(http, mock: MockHelpdesk, store) -> None:
    mock.set_faults({"forged_webhook": True})
    response = await mock.send_webhook(http, HOOK, "ticket.created", mock.tickets[0])
    assert response.status_code == 401 and "does not match" in response.json()["error"]["message"]
    assert store.count() == 0


@pytest.mark.parametrize("age", [301, -301])
async def test_p03_stale_or_future_webhook_is_rejected(
    http, mock: MockHelpdesk, clock, store, age: int
) -> None:
    response = await mock.send_webhook(http, HOOK, "ticket.created", mock.tickets[0], int(clock.now) - age)
    assert response.status_code == 401 and "tolerance" in response.json()["error"]["message"]
    assert store.count() == 0


@pytest.mark.parametrize("header", [None, "garbage", "t=1800000000"])
async def test_p03_missing_or_malformed_signature_is_rejected(http, mock: MockHelpdesk, header) -> None:
    raw, _ = mock.webhook("ticket.created", mock.tickets[0])
    headers = {"X-Helios-Signature": header} if header else {}
    assert (await http.post(HOOK, content=raw, headers=headers)).status_code == 401


@pytest.mark.catches("retry-duplicates")
async def test_p03_duplicate_webhook_is_idempotent(http, mock: MockHelpdesk, store) -> None:
    raw, headers = mock.webhook("ticket.created", mock.tickets[0])
    first = await http.post(HOOK, content=raw, headers=headers)
    second = await http.post(HOOK, content=raw, headers=headers)  # Helios retried: same event again
    assert [first.json()["result"], second.json()["result"]] == ["inserted", "unchanged"]
    assert store.count() == 1


@pytest.mark.catches("retry-duplicates")
async def test_p03_out_of_order_webhooks_keep_the_newer(http, mock: MockHelpdesk, store) -> None:
    created = mock.tickets[0]
    updated = {**created, "status": "solved", "updated_at": "2026-11-02T09:00:00Z"}
    await mock.send_webhook(http, HOOK, "ticket.updated", updated)
    late = await mock.send_webhook(http, HOOK, "ticket.created", created)
    assert late.status_code == 200 and late.json()["result"] == "stale"
    assert store.count() == 1
    assert store.get(created["id"]).status == "solved"


async def test_p03_webhook_with_a_changed_schema_is_refused(http, mock: MockHelpdesk, store) -> None:
    mock.set_faults({"changed_schema": True})
    response = await mock.send_webhook(http, HOOK, "ticket.created", mock.tickets[0])
    assert response.status_code == 422 and response.json()["error"]["code"] == "schema_drift"
    assert store.count() == 0
