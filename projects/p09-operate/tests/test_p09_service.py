"""The HTTP API: who is asking, tagging, drafting, streaming with TTFT, feedback, and failures as statuses."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from helios_ops.costs import Budget, CostLedger, SpendGuard
from helios_ops.service import create_app
from p09_fakes import BrokenModel

AS_ACC1 = {"X-Customer-Id": "acc_0001"}


@pytest.fixture
def make_client(make_assistant: Callable[..., Any]) -> Callable[..., TestClient]:
    return lambda **overrides: TestClient(create_app(make_assistant(**overrides)))


def events(body: str) -> list[tuple[str, dict[str, Any]]]:
    """Parse a server-sent event stream into (event name, data) pairs; unnamed events are "message"."""
    parsed = []
    for block in body.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        parsed.append((fields.get("event", "message"), json.loads(fields["data"])))
    return parsed


def test_tag_and_draft(make_client: Callable[..., TestClient]) -> None:
    client = make_client()
    tag = client.post("/tag", json={"subject": "Locked out", "body": "after three tries"}, headers=AS_ACC1)
    assert tag.status_code == 200
    assert tag.json() | {"cost_usd": 0} == {
        "label": "login",
        "confidence": 0.99,
        "model": "qwen3:1.7b",
        "escalated": False,
        "cost_usd": 0,
    }
    draft = client.post("/draft", json={"question": "What is my SLA?"}, headers=AS_ACC1).json()
    assert draft["text"].startswith("Draft for acc_0001") and draft["cached"] is False


def test_identity_comes_from_the_gateway_header(make_client: Callable[..., TestClient]) -> None:
    client = make_client()
    assert client.post("/draft", json={"question": "hi"}).status_code == 422
    unknown = client.post("/draft", json={"question": "hi"}, headers={"X-Customer-Id": "acc_9999"})
    assert unknown.status_code == 403
    assert unknown.json()["error"]["code"] == "unknown_customer"


def test_the_stream_sends_chunks_then_done_with_ttft(make_client: Callable[..., TestClient]) -> None:
    client = make_client()
    response = client.post("/draft/stream", json={"question": "Can I get a refund?"}, headers=AS_ACC1)
    assert response.headers["content-type"].startswith("text/event-stream")
    parsed = events(response.text)
    *chunks, (last, done) = parsed
    assert last == "done" and done["id"].startswith("d")
    assert (
        "".join(data["text"] for _, data in chunks).strip()
        == "Draft for acc_0001 on the business plan: Can I get a refund?"
    )
    assert 0 <= done["ttft_ms"] <= done["total_ms"]

    again = events(
        client.post("/draft/stream", json={"question": "can i get a refund"}, headers=AS_ACC1).text
    )
    assert len(again) == 2  # the cached draft arrives as one chunk


def test_a_model_failure_mid_stream_is_an_error_event(make_client: Callable[..., TestClient]) -> None:
    client = make_client(drafter=BrokenModel())
    parsed = events(client.post("/draft/stream", json={"question": "hi"}, headers=AS_ACC1).text)
    assert parsed[0] == ("message", {"text": "Thanks "})
    assert parsed[-1][0] == "error"
    assert client.post("/draft", json={"question": "hi"}, headers=AS_ACC1).status_code == 502


def test_over_budget_is_429_before_the_stream_starts(make_client: Callable[..., TestClient]) -> None:
    ledger = CostLedger()
    ledger.record("acc_0001", "draft", 1.0)
    client = make_client(guard=SpendGuard(ledger, {"acc_0001": Budget(1.0)}))
    response = client.post("/draft/stream", json={"question": "hi"}, headers=AS_ACC1)
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "budget_exceeded"


def test_feedback_and_edits_are_recorded_against_the_draft(make_client: Callable[..., TestClient]) -> None:
    client = make_client()
    draft = client.post("/draft", json={"question": "Where are my invoices?"}, headers=AS_ACC1).json()
    assert client.post(f"/drafts/{draft['id']}/feedback", json={"thumbs_up": False}).status_code == 204
    sent = client.post(f"/drafts/{draft['id']}/sent", json={"text": draft["text"]})
    assert sent.json() == {"edit_ratio": 0.0}
    assert client.post("/drafts/d999999/feedback", json={"thumbs_up": True}).status_code == 404
    assert client.get("/healthz").json() == {"status": "ok"}
