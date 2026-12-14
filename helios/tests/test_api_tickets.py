"""Tickets: cursor pagination, filters, create/update, schema drift, errors; plus accounts and orders."""

from __future__ import annotations

import base64
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helios.db import Ticket
from sqlalchemy import func, select

CLIENT = {"client_id": "helios-demo-client", "client_secret": "demo-secret-not-real-0001"}
NEW_TICKET = {
    "account_id": "acc_0001",
    "subject": "Export stops at 10,000 rows",
    "body": "Our CSV export is cut off.",
    "requester_email": "someone@example.test",
    "tags": ["Data", "export", "data"],
}


@pytest.fixture
def auth(client: TestClient) -> dict[str, str]:
    token = client.post("/oauth/token", data=CLIENT).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _count(app: FastAPI, **where: str) -> int:
    with app.state.sessions() as s:
        stmt = select(func.count()).select_from(Ticket)
        for name, value in where.items():
            stmt = stmt.where(getattr(Ticket, name) == value)
        return int(s.scalar(stmt) or 0)


def _walk(client: TestClient, auth: dict[str, str], **params: object) -> list[dict]:
    tickets: list[dict] = []
    cursor = None
    while True:
        query = {**params, **({"cursor": cursor} if cursor else {})}
        r = client.get("/api/v2/tickets", params=query, headers=auth)
        assert r.status_code == 200, r.text
        body = r.json()
        tickets += body["tickets"]
        cursor = body["next_cursor"]
        if cursor is None:
            return tickets


def test_walk_every_page_matches_seeded_count(app: FastAPI, client: TestClient, auth: dict[str, str]) -> None:
    tickets = _walk(client, auth, limit=100)
    assert len(tickets) == _count(app) == 2500
    assert len({t["id"] for t in tickets}) == 2500
    keys = [(t["updated_at"], t["id"]) for t in tickets]
    assert keys == sorted(keys)


def test_default_limit_and_bounds(client: TestClient, auth: dict[str, str]) -> None:
    body = client.get("/api/v2/tickets", headers=auth).json()
    assert len(body["tickets"]) == 50
    assert body["next_cursor"]
    for bad in (0, 101, "x"):
        r = client.get("/api/v2/tickets", params={"limit": bad}, headers=auth)
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "validation_error"


def test_last_page_has_null_cursor(client: TestClient, auth: dict[str, str]) -> None:
    r = client.get("/api/v2/tickets", params={"limit": 100, "account_id": "acc_0002"}, headers=auth)
    body = r.json()
    assert body["next_cursor"] is None
    assert all(t["account_id"] == "acc_0002" for t in body["tickets"])


def test_ticket_shape(client: TestClient, auth: dict[str, str]) -> None:
    t = client.get("/api/v2/tickets/10001", headers=auth).json()
    assert set(t) == {
        "id", "account_id", "subject", "body", "status", "priority", "channel",
        "requester_email", "language", "tags", "created_at", "updated_at",
    }  # fmt: skip
    assert t["created_at"].endswith("Z") and "T" in t["created_at"]
    assert isinstance(t["tags"], list)


def test_cursor_is_stable_and_opaque(client: TestClient, auth: dict[str, str]) -> None:
    first = client.get("/api/v2/tickets", params={"limit": 20}, headers=auth).json()
    again = client.get("/api/v2/tickets", params={"limit": 20}, headers=auth).json()
    assert first["next_cursor"] == again["next_cursor"]
    page2 = client.get(
        "/api/v2/tickets", params={"limit": 20, "cursor": first["next_cursor"]}, headers=auth
    ).json()
    # A new ticket (updated now, i.e. last) doesn't shift pages already handed out.
    assert client.post("/api/v2/tickets", json=NEW_TICKET, headers=auth).status_code == 201
    page2_again = client.get(
        "/api/v2/tickets", params={"limit": 20, "cursor": first["next_cursor"]}, headers=auth
    ).json()
    assert page2_again == page2
    assert {t["id"] for t in page2["tickets"]}.isdisjoint({t["id"] for t in first["tickets"]})


def test_invalid_cursor_400(client: TestClient, auth: dict[str, str]) -> None:
    for bad in ("not-a-cursor", base64.urlsafe_b64encode(b'{"x":1}').decode()):
        r = client.get("/api/v2/tickets", params={"cursor": bad}, headers=auth)
        assert r.status_code == 400
        assert r.json()["error"]["code"] == "invalid_cursor"


def test_updated_since_filter(client: TestClient, auth: dict[str, str]) -> None:
    since = "2026-11-25T00:00:00Z"
    tickets = _walk(client, auth, limit=100, updated_since=since)
    assert tickets
    assert all(t["updated_at"] >= since for t in tickets)
    everything = _walk(client, auth, limit=100)
    assert len(tickets) == sum(1 for t in everything if t["updated_at"] >= since)
    # An offset is accepted too (and a "+" that arrived as a space).
    same = client.get("/api/v2/tickets", params={"updated_since": "2026-11-25T01:00:00+01:00"}, headers=auth)
    assert same.json()["tickets"][0] == tickets[0]
    spaced = client.get(
        "/api/v2/tickets", params={"updated_since": "2026-11-25T01:00:00 01:00"}, headers=auth
    )
    assert spaced.json()["tickets"][0] == tickets[0]
    r = client.get("/api/v2/tickets", params={"updated_since": "yesterday"}, headers=auth)
    assert r.status_code == 422


def test_status_and_account_filters(app: FastAPI, client: TestClient, auth: dict[str, str]) -> None:
    tickets = _walk(client, auth, limit=100, status="open")
    assert len(tickets) == _count(app, status="open")
    assert {t["status"] for t in tickets} == {"open"}
    tickets = _walk(client, auth, limit=100, status="solved", account_id="acc_0003")
    assert len(tickets) == _count(app, status="solved", account_id="acc_0003")
    assert client.get("/api/v2/tickets", params={"status": "nope"}, headers=auth).status_code == 422


def test_create_ticket(client: TestClient, auth: dict[str, str]) -> None:
    r = client.post("/api/v2/tickets", json=NEW_TICKET, headers=auth)
    assert r.status_code == 201
    t = r.json()
    assert t["id"] == 12501
    assert t["status"] == "open" and t["priority"] == "normal" and t["channel"] == "web"
    assert t["tags"] == ["data", "export"]
    assert t["created_at"] == t["updated_at"] and t["created_at"].endswith("Z")
    assert client.get("/api/v2/tickets/12501", headers=auth).json() == t
    # It shows up last in a full listing.
    assert _walk(client, auth, limit=100)[-1]["id"] == 12501


@pytest.mark.parametrize(
    "change",
    [
        {"requester_email": "not-an-email"},
        {"priority": "whenever"},
        {"subject": ""},
        {"account_id": "acc_9999"},
        {"surprise": True},
    ],
)
def test_create_ticket_validation(client: TestClient, auth: dict[str, str], change: dict) -> None:
    r = client.post("/api/v2/tickets", json={**NEW_TICKET, **change}, headers=auth)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
    assert r.json()["error"]["message"]


def test_patch_ticket_bumps_updated_at(client: TestClient, auth: dict[str, str]) -> None:
    before = client.get("/api/v2/tickets/10001", headers=auth).json()
    r = client.patch(
        "/api/v2/tickets/10001",
        json={"status": "pending", "priority": "urgent", "tags": ["vip"]},
        headers=auth,
    )
    assert r.status_code == 200
    after = r.json()
    assert (after["status"], after["priority"], after["tags"]) == ("pending", "urgent", ["vip"])
    assert after["updated_at"] > before["updated_at"]
    assert after["created_at"] == before["created_at"]
    assert after["subject"] == before["subject"]


def test_patch_validation_and_404(client: TestClient, auth: dict[str, str]) -> None:
    assert client.patch("/api/v2/tickets/10001", json={}, headers=auth).status_code == 422
    assert client.patch("/api/v2/tickets/10001", json={"status": "gone"}, headers=auth).status_code == 422
    assert client.patch("/api/v2/tickets/10001", json={"subject": "x"}, headers=auth).status_code == 422
    assert client.patch("/api/v2/tickets/10001", json={"status": None}, headers=auth).status_code == 422
    r = client.patch("/api/v2/tickets/99999", json={"status": "open"}, headers=auth)
    assert r.status_code == 404


def test_json_errors_for_404_and_unknown_routes(client: TestClient, auth: dict[str, str]) -> None:
    r = client.get("/api/v2/tickets/99999", headers=auth)
    assert r.status_code == 404
    assert r.json() == {"error": {"code": "not_found", "message": "Ticket 99999 not found"}}
    r = client.get("/api/v2/nothing-here", headers=auth)
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"
    r = client.get("/api/v2/tickets/abc", headers=auth)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
    r = client.post(
        "/api/v2/tickets", content=b"{not json", headers={**auth, "Content-Type": "application/json"}
    )
    assert r.status_code == 422
    assert "error" in r.json()


def test_schema_v3_fault(app: FastAPI, client: TestClient, auth: dict[str, str]) -> None:
    plain = client.get("/api/v2/tickets/10001", headers=auth).json()
    app.state.faults.update({"schema_v3": True})
    drifted = client.get("/api/v2/tickets/10001", headers=auth).json()
    assert "requester_email" not in drifted
    assert drifted["requester"] == {"email": plain["requester_email"]}
    listed = client.get("/api/v2/tickets", params={"limit": 3}, headers=auth).json()["tickets"]
    assert all("requester" in t and "requester_email" not in t for t in listed)
    # A v3-style create body is accepted.
    body = {k: v for k, v in NEW_TICKET.items() if k != "requester_email"}
    r = client.post("/api/v2/tickets", json={**body, "requester": {"email": "v3@example.test"}}, headers=auth)
    assert r.status_code == 201
    assert r.json()["requester"] == {"email": "v3@example.test"}


def test_missing_page_fault(app: FastAPI, client: TestClient, auth: dict[str, str]) -> None:
    app.state.faults.update({"missing_page": True})
    page1 = client.get("/api/v2/tickets", params={"limit": 10}, headers=auth).json()
    page2 = client.get("/api/v2/tickets", params={"limit": 10, "cursor": page1["next_cursor"]}, headers=auth)
    assert page2.status_code == 200
    page3 = client.get(
        "/api/v2/tickets", params={"limit": 10, "cursor": page2.json()["next_cursor"]}, headers=auth
    )
    assert page3.status_code == 404
    assert page3.json()["error"]["code"] == "not_found"
    app.state.faults.reset()
    page3 = client.get(
        "/api/v2/tickets", params={"limit": 10, "cursor": page2.json()["next_cursor"]}, headers=auth
    )
    assert page3.status_code == 200


def test_cursor_payload_is_updated_at_and_id(client: TestClient, auth: dict[str, str]) -> None:
    body = client.get("/api/v2/tickets", params={"limit": 5}, headers=auth).json()
    cursor = body["next_cursor"]
    data = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
    assert data["u"] == body["tickets"][-1]["updated_at"]
    assert data["i"] == body["tickets"][-1]["id"]


def test_accounts(client: TestClient, auth: dict[str, str]) -> None:
    accounts = client.get("/api/v2/accounts", headers=auth).json()["accounts"]
    assert [a["id"] for a in accounts][:2] == ["acc_0001", "acc_0002"]
    one = client.get("/api/v2/accounts/acc_0007", headers=auth).json()
    assert set(one) == {"id", "name", "plan", "region", "timezone", "created_at"}
    assert client.get("/api/v2/accounts/acc_9999", headers=auth).status_code == 404


def test_orders(client: TestClient, auth: dict[str, str]) -> None:
    order = client.get("/api/v2/orders/ord_100001", headers=auth).json()
    assert order["total_cents"] > 0 and order["currency"] == "USD" and order["refunds"] == []
    listed = client.get(
        "/api/v2/orders", params={"customer_email": order["customer_email"].upper()}, headers=auth
    ).json()["orders"]
    assert "ord_100001" in [o["id"] for o in listed]
    assert all(o["customer_email"] == order["customer_email"] for o in listed)
    assert client.get("/api/v2/orders", headers=auth).status_code == 422
    assert client.get("/api/v2/orders/ord_1", headers=auth).status_code == 404
