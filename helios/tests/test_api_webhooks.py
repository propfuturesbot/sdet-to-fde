"""Webhooks: registration, signed delivery, retries and the duplicate/forged/out-of-order faults.

Delivery goes through an httpx.MockTransport on app.state.api, so nothing touches the network.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Callable

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helios.api.webhooks import verify

CLIENT = {"client_id": "helios-demo-client", "client_secret": "demo-secret-not-real-0001"}
NEW_TICKET = {
    "account_id": "acc_0001",
    "subject": "Webhook test",
    "body": "Hello",
    "requester_email": "hook@example.test",
}
RECEIVER = "https://receiver.example.test/hooks"


class Receiver:
    """Records every request; answers with the next status in `script` (then 200)."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.script: list[int] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.script.pop(0) if self.script else 200)

    def events(self) -> list[dict]:
        return [json.loads(r.content) for r in self.requests]


@pytest.fixture
def receiver(app: FastAPI) -> Receiver:
    rec = Receiver()
    app.state.api.webhook_transport = httpx.MockTransport(rec)
    app.state.api.retry_backoff = 0
    return rec


@pytest.fixture
def auth(client: TestClient) -> dict[str, str]:
    token = client.post("/oauth/token", data=CLIENT).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def register(client: TestClient, auth: dict[str, str]) -> Callable[..., dict]:
    def _register(events: list[str] | None = None, url: str = RECEIVER) -> dict:
        r = client.post("/api/v2/webhooks", json={"url": url, "events": events or ["ticket.*"]}, headers=auth)
        assert r.status_code == 201, r.text
        return r.json()

    return _register


def _create(client: TestClient, auth: dict[str, str]) -> dict:
    r = client.post("/api/v2/tickets", json=NEW_TICKET, headers=auth)
    assert r.status_code == 201
    return r.json()


def test_register_list_delete(
    client: TestClient, auth: dict[str, str], register: Callable[..., dict]
) -> None:
    hook = register(["ticket.created"])
    assert hook["id"].startswith("wh_") and hook["secret"].startswith("whsec_")
    listed = client.get("/api/v2/webhooks", headers=auth).json()["webhooks"]
    assert [h["id"] for h in listed] == [hook["id"]]
    assert "secret" not in listed[0]
    assert client.delete(f"/api/v2/webhooks/{hook['id']}", headers=auth).status_code == 204
    assert client.get("/api/v2/webhooks", headers=auth).json()["webhooks"] == []
    r = client.delete(f"/api/v2/webhooks/{hook['id']}", headers=auth)
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_register_validation(client: TestClient, auth: dict[str, str]) -> None:
    bodies = [
        {"url": "ftp://x", "events": ["ticket.created"]},
        {"url": RECEIVER, "events": ["order.paid"]},
        {"url": RECEIVER, "events": []},
    ]
    for body in bodies:
        r = client.post("/api/v2/webhooks", json=body, headers=auth)
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "validation_error"


def test_delivery_is_signed_with_the_secret(
    client: TestClient, auth: dict[str, str], register: Callable[..., dict], receiver: Receiver
) -> None:
    secret = register()["secret"]
    ticket = _create(client, auth)
    assert len(receiver.requests) == 1
    request = receiver.requests[0]
    assert str(request.url) == RECEIVER
    event = json.loads(request.content)
    assert event["type"] == "ticket.created"
    assert event["id"].startswith("evt_") and event["created_at"].endswith("Z")
    assert event["data"] == {"ticket": ticket}
    header = request.headers["X-Helios-Signature"]
    # Verify by hand, exactly as the contract describes it.
    parts = dict(p.split("=", 1) for p in header.split(","))
    expected = hmac.new(
        secret.encode(), f"{parts['t']}.".encode() + request.content, hashlib.sha256
    ).hexdigest()
    assert hmac.compare_digest(parts["v1"], expected)
    assert verify(secret, header, request.content)
    assert not verify("whsec_wrong", header, request.content)
    assert not verify(secret, header, request.content + b" ")


def test_update_event_and_event_filter(
    client: TestClient, auth: dict[str, str], register: Callable[..., dict], receiver: Receiver
) -> None:
    register(["ticket.updated"])
    ticket = _create(client, auth)
    assert receiver.requests == []
    client.patch(f"/api/v2/tickets/{ticket['id']}", json={"status": "solved"}, headers=auth)
    events = receiver.events()
    assert [e["type"] for e in events] == ["ticket.updated"]
    assert events[0]["data"]["ticket"]["status"] == "solved"


def test_each_matching_webhook_gets_it(
    client: TestClient, auth: dict[str, str], register: Callable[..., dict], receiver: Receiver
) -> None:
    register(url="https://a.example.test/h")
    register(["*"], url="https://b.example.test/h")
    _create(client, auth)
    assert sorted(r.url.host for r in receiver.requests) == ["a.example.test", "b.example.test"]


def test_retries_non_2xx_then_succeeds(
    client: TestClient, auth: dict[str, str], register: Callable[..., dict], receiver: Receiver
) -> None:
    register()
    receiver.script = [500, 502]
    _create(client, auth)
    assert len(receiver.requests) == 3
    assert len({json.loads(r.content)["id"] for r in receiver.requests}) == 1


def test_gives_up_after_three_retries(
    client: TestClient, auth: dict[str, str], register: Callable[..., dict], receiver: Receiver
) -> None:
    register()
    receiver.script = [500] * 10
    r = client.post("/api/v2/tickets", json=NEW_TICKET, headers=auth)
    assert r.status_code == 201
    assert len(receiver.requests) == 4  # first try + 3 retries


def test_network_errors_are_retried(
    app: FastAPI, client: TestClient, auth: dict[str, str], register: Callable[..., dict]
) -> None:
    calls: list[int] = []

    def flaky(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(204)

    app.state.api.webhook_transport = httpx.MockTransport(flaky)
    app.state.api.retry_backoff = 0
    register()
    _create(client, auth)
    assert len(calls) == 2


def test_duplicate_webhooks_fault(
    app: FastAPI, client: TestClient, auth: dict[str, str], register: Callable[..., dict], receiver: Receiver
) -> None:
    secret = register()["secret"]
    app.state.faults.update({"duplicate_webhooks": True})
    _create(client, auth)
    events = receiver.events()
    assert len(events) == 2
    assert events[0] == events[1]
    assert all(verify(secret, r.headers["X-Helios-Signature"], r.content) for r in receiver.requests)


def test_forge_webhooks_fault(
    app: FastAPI, client: TestClient, auth: dict[str, str], register: Callable[..., dict], receiver: Receiver
) -> None:
    secret = register()["secret"]
    app.state.faults.update({"forge_webhooks": True})
    _create(client, auth)
    request = receiver.requests[0]
    assert not verify(secret, request.headers["X-Helios-Signature"], request.content)


def test_out_of_order_webhooks_fault(
    app: FastAPI, client: TestClient, auth: dict[str, str], register: Callable[..., dict], receiver: Receiver
) -> None:
    register()
    app.state.faults.update({"out_of_order_webhooks": True})
    ticket = _create(client, auth)
    assert receiver.requests == []  # held back
    client.patch(f"/api/v2/tickets/{ticket['id']}", json={"priority": "high"}, headers=auth)
    events = receiver.events()
    assert [e["type"] for e in events] == ["ticket.updated", "ticket.created"]
    assert {e["data"]["ticket"]["id"] for e in events} == {ticket["id"]}


def test_in_order_without_the_fault(
    client: TestClient, auth: dict[str, str], register: Callable[..., dict], receiver: Receiver
) -> None:
    register()
    ticket = _create(client, auth)
    client.patch(f"/api/v2/tickets/{ticket['id']}", json={"priority": "high"}, headers=auth)
    assert [e["type"] for e in receiver.events()] == ["ticket.created", "ticket.updated"]
