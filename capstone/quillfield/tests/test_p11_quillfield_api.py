"""Quillfield itself: the seed is deterministic, the documented API works as documented, and the mailbox
export in materials/ is what the seed produces. (The planted problems are tested by the reference
solution's probes, against this system in-process.)"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from quillfield.api import DEMO_API_KEYS, create_app
from quillfield.inbox import build_inbox, email_json
from quillfield.planted import PLANTED_NAMES, Planted
from quillfield.world import N_SHIPMENTS, SEED_END, build

KEY = {"X-Api-Key": DEMO_API_KEYS[0]}
MATERIALS = Path(__file__).resolve().parents[1] / "materials"


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def api(clock: Clock) -> Iterator[TestClient]:
    with TestClient(create_app(Planted.none(), clock=clock), base_url="http://quillfield.test") as client:
        yield client


def test_the_same_seed_builds_the_same_world() -> None:
    first, second = build(), build()
    assert first.events == second.events
    assert first.shipments == second.shipments
    assert len(first.shipments) == N_SHIPMENTS
    assert max(e.received_at for e in first.events) <= SEED_END


def test_event_ids_follow_the_order_the_tms_received_them() -> None:
    events = build().events
    assert [e.id for e in events] == list(range(1, len(events) + 1))
    assert all(a.received_at <= b.received_at for a, b in zip(events, events[1:], strict=False))


def test_the_fixed_world_differs_only_where_a_problem_was_planted() -> None:
    shipped, fixed = build(), build(Planted.none())
    changed = {pro for pro in fixed.shipments if shipped.shipments[pro] != fixed.shipments[pro]}
    assert {shipped.shipments[pro].shipper_id for pro in changed} == {"shp_007"}  # pounds, nothing else


def test_the_mailbox_export_is_what_the_seed_produces() -> None:
    emails, truths = build_inbox()
    committed = [json.loads(line) for line in (MATERIALS / "exceptions-inbox.jsonl").read_text().splitlines()]
    assert committed == [email_json(e) for e in emails]
    assert len(truths) == len(emails) == 41


def test_every_example_address_is_fictional() -> None:
    emails, _ = build_inbox()
    domains = {e.sender.split("@")[1] for e in emails}
    assert all(d.endswith(("example.com", "example.org")) for d in domains)


def test_the_api_needs_a_key(api: TestClient) -> None:
    assert api.get("/api/v1/shipments").status_code == 401
    wrong = api.get("/api/v1/shipments", headers={"X-Api-Key": "nope"})
    assert wrong.json()["error"]["code"] == "invalid_api_key"
    assert api.get("/health").status_code == 200


def test_shipments_page_by_number_in_pro_order(api: TestClient) -> None:
    body = api.get("/api/v1/shipments", params={"per_page": 10, "page": 2}, headers=KEY).json()
    pros = [s["pro"] for s in body["shipments"]]
    assert pros == sorted(pros) and len(pros) == 10
    assert (body["total"], body["total_pages"]) == (N_SHIPMENTS, N_SHIPMENTS // 10)


def test_per_page_over_the_maximum_is_refused(api: TestClient) -> None:
    response = api.get("/api/v1/shipments", params={"per_page": 101}, headers=KEY)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_a_shipment_and_its_events(api: TestClient) -> None:
    shipment = api.get("/api/v1/shipments/QF4100052", headers=KEY).json()
    events = api.get("/api/v1/shipments/QF4100052/events", headers=KEY).json()["events"]
    assert shipment["service"] in {"standard", "guaranteed"}
    assert events and events[0]["code"] == "PU"
    assert api.get("/api/v1/shipments/QF4199999", headers=KEY).status_code == 404


def test_reporting_an_exception_is_idempotent(api: TestClient) -> None:
    url = "/api/v1/shipments/QF4100052/exceptions"
    body = {"code": "WTH", "note": "ice", "reported_by": "test"}
    headers = KEY | {"Idempotency-Key": "k1"}
    first, again = api.post(url, json=body, headers=headers), api.post(url, json=body, headers=headers)
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json() == first.json() and again.headers["Idempotent-Replayed"] == "true"
    other = api.post(url, json=body | {"code": "DAM"}, headers=headers)
    assert other.status_code == 409  # on the fixed system


def test_an_exception_needs_a_known_code_and_a_key(api: TestClient) -> None:
    url = "/api/v1/shipments/QF4100052/exceptions"
    body = {"code": "WX", "note": "ice", "reported_by": "test"}
    assert api.post(url, json=body, headers=KEY | {"Idempotency-Key": "k"}).status_code == 422
    assert api.post(url, json=body | {"code": "WTH"}, headers=KEY).status_code == 422


def test_the_rate_limit_is_per_key_and_resets_with_the_window(api: TestClient, clock: Clock) -> None:
    for _ in range(60):
        assert api.get("/api/v1/exception-codes", headers=KEY).status_code == 200
    limited = api.get("/api/v1/exception-codes", headers=KEY)
    assert limited.status_code == 429 and limited.headers["Retry-After"] == "60"
    assert api.get("/api/v1/exception-codes", headers={"X-Api-Key": DEMO_API_KEYS[1]}).status_code == 200
    clock.t += 60
    assert api.get("/api/v1/exception-codes", headers=KEY).headers["X-RateLimit-Remaining"] == "59"


def test_fixes_can_be_chosen_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QUILLFIELD_FIXED", "all")
    assert Planted.from_env() == Planted.none()
    monkeypatch.setenv("QUILLFIELD_FIXED", "page_cap, weight_in_pounds")
    assert Planted.from_env() == Planted().without("page_cap", "weight_in_pounds")
    monkeypatch.setenv("QUILLFIELD_FIXED", "page-cap")
    with pytest.raises(ValueError, match="unknown planted"):
        Planted.from_env()
    assert Planted.only(*PLANTED_NAMES) == Planted()
