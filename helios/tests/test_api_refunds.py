"""Refunds: Idempotency-Key replay, conflict, over-refund and order status."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helios.db import Order
from sqlalchemy import select

CLIENT = {"client_id": "helios-demo-client", "client_secret": "demo-secret-not-real-0001"}


def _seeded(app: FastAPI, status: str) -> Order:
    with app.state.sessions() as s:
        return s.scalars(select(Order).where(Order.status == status).order_by(Order.id)).first()


@pytest.fixture
def order(app: FastAPI) -> Order:
    """The first delivered order in the seed (no refunds yet)."""
    return _seeded(app, "delivered")


@pytest.fixture
def auth(client: TestClient) -> dict[str, str]:
    token = client.post("/oauth/token", data=CLIENT).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def refund(client: TestClient, auth: dict[str, str], order: Order):  # type: ignore[no-untyped-def]
    def _refund(key: str | None, **body: object):  # type: ignore[no-untyped-def]
        headers = {**auth, **({"Idempotency-Key": key} if key else {})}
        return client.post(
            "/api/v2/refunds", json={"order_id": order.id, "reason": "damaged", **body}, headers=headers
        )

    return _refund


def _order(client: TestClient, auth: dict[str, str], order: Order) -> dict:
    return client.get(f"/api/v2/orders/{order.id}", headers=auth).json()


def test_seed_order_matches_the_api(client: TestClient, auth: dict[str, str], order: Order) -> None:
    got = _order(client, auth, order)
    assert (got["status"], got["total_cents"]) == ("delivered", order.total_cents)


def test_first_call_201_replay_200_same_refund(
    client: TestClient, auth: dict[str, str], order: Order, refund
) -> None:  # type: ignore[no-untyped-def]
    first = refund("key-1", amount_cents=1000)
    assert first.status_code == 201
    replay = refund("key-1", amount_cents=1000)
    assert replay.status_code == 200
    assert replay.json() == first.json()
    assert replay.headers["Idempotent-Replayed"] == "true"
    order = _order(client, auth, order)
    assert len(order["refunds"]) == 1
    assert order["status"] == "partially_refunded"


def test_same_key_different_body_409(client: TestClient, auth: dict[str, str], order: Order, refund) -> None:  # type: ignore[no-untyped-def]
    assert refund("key-2", amount_cents=1000).status_code == 201
    r = refund("key-2", amount_cents=2000)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "idempotency_conflict"
    assert len(_order(client, auth, order)["refunds"]) == 1


def test_over_refund_422_counts_prior_refunds(
    client: TestClient, auth: dict[str, str], order: Order, refund
) -> None:  # type: ignore[no-untyped-def]
    total = order.total_cents
    r = refund("too-much", amount_cents=total + 1)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "refund_exceeds_balance"
    first = total - 1000
    assert refund("part-1", amount_cents=first).status_code == 201
    assert refund("part-2", amount_cents=1001).status_code == 422
    last = refund("part-3", amount_cents=1000)
    assert last.status_code == 201
    assert _order(client, auth, order)["status"] == "refunded"
    assert refund("part-4", amount_cents=1).status_code == 422


def test_seeded_refunded_order_cannot_be_refunded_again(
    client: TestClient, auth: dict[str, str], app: FastAPI
) -> None:
    refunded = _seeded(app, "refunded")
    r = client.post(
        "/api/v2/refunds",
        json={"order_id": refunded.id, "amount_cents": 100},
        headers={**auth, "Idempotency-Key": "k"},
    )
    assert r.status_code == 422


def test_idempotency_key_required(refund) -> None:  # type: ignore[no-untyped-def]
    r = refund(None, amount_cents=100)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "idempotency_key_required"


def test_refund_validation_and_unknown_order(client: TestClient, auth: dict[str, str], refund) -> None:  # type: ignore[no-untyped-def]
    assert refund("neg", amount_cents=-5).status_code == 422
    assert refund("zero", amount_cents=0).status_code == 422
    r = client.post(
        "/api/v2/refunds",
        json={"order_id": "ord_999999", "amount_cents": 100},
        headers={**auth, "Idempotency-Key": "missing"},
    )
    assert r.status_code == 404
