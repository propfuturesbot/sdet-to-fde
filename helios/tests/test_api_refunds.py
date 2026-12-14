"""Refunds: Idempotency-Key replay, conflict, over-refund and order status."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

CLIENT = {"client_id": "helios-demo-client", "client_secret": "demo-secret-not-real-0001"}
ORDER = "ord_100001"  # delivered, 59000 cents in the seed


@pytest.fixture
def auth(client: TestClient) -> dict[str, str]:
    token = client.post("/oauth/token", data=CLIENT).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _refund(client: TestClient, auth: dict[str, str], key: str | None, **body: object):  # type: ignore[no-untyped-def]
    headers = {**auth, **({"Idempotency-Key": key} if key else {})}
    return client.post(
        "/api/v2/refunds", json={"order_id": ORDER, "reason": "damaged", **body}, headers=headers
    )


def _order(client: TestClient, auth: dict[str, str]) -> dict:
    return client.get(f"/api/v2/orders/{ORDER}", headers=auth).json()


def test_seed_order_is_what_the_tests_expect(client: TestClient, auth: dict[str, str]) -> None:
    order = _order(client, auth)
    assert (order["status"], order["total_cents"]) == ("delivered", 59000)


def test_first_call_201_replay_200_same_refund(client: TestClient, auth: dict[str, str]) -> None:
    first = _refund(client, auth, "key-1", amount_cents=1000)
    assert first.status_code == 201
    replay = _refund(client, auth, "key-1", amount_cents=1000)
    assert replay.status_code == 200
    assert replay.json() == first.json()
    assert replay.headers["Idempotent-Replayed"] == "true"
    order = _order(client, auth)
    assert len(order["refunds"]) == 1
    assert order["status"] == "partially_refunded"


def test_same_key_different_body_409(client: TestClient, auth: dict[str, str]) -> None:
    assert _refund(client, auth, "key-2", amount_cents=1000).status_code == 201
    r = _refund(client, auth, "key-2", amount_cents=2000)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "idempotency_conflict"
    assert len(_order(client, auth)["refunds"]) == 1


def test_over_refund_422_counts_prior_refunds(client: TestClient, auth: dict[str, str]) -> None:
    r = _refund(client, auth, "too-much", amount_cents=59001)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "refund_exceeds_balance"
    assert _refund(client, auth, "part-1", amount_cents=50000).status_code == 201
    assert _refund(client, auth, "part-2", amount_cents=9001).status_code == 422
    last = _refund(client, auth, "part-3", amount_cents=9000)
    assert last.status_code == 201
    assert _order(client, auth)["status"] == "refunded"
    assert _refund(client, auth, "part-4", amount_cents=1).status_code == 422


def test_seeded_refunded_order_cannot_be_refunded_again(client: TestClient, auth: dict[str, str]) -> None:
    r = client.post(
        "/api/v2/refunds",
        json={"order_id": "ord_100002", "amount_cents": 100},
        headers={**auth, "Idempotency-Key": "k"},
    )
    assert r.status_code == 422


def test_idempotency_key_required(client: TestClient, auth: dict[str, str]) -> None:
    r = _refund(client, auth, None, amount_cents=100)
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "idempotency_key_required"


def test_refund_validation_and_unknown_order(client: TestClient, auth: dict[str, str]) -> None:
    assert _refund(client, auth, "neg", amount_cents=-5).status_code == 422
    assert _refund(client, auth, "zero", amount_cents=0).status_code == 422
    r = client.post(
        "/api/v2/refunds",
        json={"order_id": "ord_999999", "amount_cents": 100},
        headers={**auth, "Idempotency-Key": "missing"},
    )
    assert r.status_code == 404
