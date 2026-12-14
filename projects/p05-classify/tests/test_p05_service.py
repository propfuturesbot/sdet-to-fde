"""The HTTP API with fake models: classify, summarise, and a summary streamed as server-sent events."""

from __future__ import annotations

import json
from collections.abc import Iterator

from fastapi.testclient import TestClient
from p05_fakes import PII_TICKET, BrokenStream, FakeClient, tag_json
from ticket_ai.pipeline import TicketAI
from ticket_ai.routing import Router
from ticket_ai.service import create_app
from ticket_ai.tickets import Ticket


class OneTicket:
    def get(self, ticket_id: int) -> Ticket | None:
        return PII_TICKET if ticket_id == PII_TICKET.id else None

    def all(self) -> Iterator[Ticket]:
        yield PII_TICKET


def api(summarizer: FakeClient | None = None) -> TestClient:
    router = Router(FakeClient(tag_json("refund", 0.9), model="qwen3:1.7b"), FakeClient(tag_json()), 0.6)
    summarizer = summarizer or FakeClient(
        "The refund for [ORDER_1] has not arrived.", chunks=["The refund for [ORD", "ER_1] has not arrived."]
    )
    return TestClient(create_app(TicketAI(router, summarizer), OneTicket()))


def events(text: str) -> list[tuple[str, dict[str, object]]]:
    """Parse a server-sent event stream into (event name, JSON data) pairs."""
    parsed = []
    for block in text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        parsed.append((fields.get("event", "message"), json.loads(fields["data"])))
    return parsed


def test_classify() -> None:
    response = api().post("/classify", json=PII_TICKET.model_dump())
    assert response.status_code == 200
    body = response.json()
    assert (body["tag"]["label"], body["model"], body["escalated"]) == ("refund", "qwen3:1.7b", False)


def test_summarize_returns_the_restored_summary() -> None:
    body = api().post("/summarize", json=PII_TICKET.model_dump()).json()
    assert body["summary"] == "The refund for ord_100055 has not arrived."


def test_stream_sends_text_events_then_timings() -> None:
    with api().stream("GET", "/summarize/stream", params={"ticket_id": PII_TICKET.id}) as response:
        assert response.headers["content-type"].startswith("text/event-stream")
        received = events(response.read().decode())
    texts = [data["text"] for name, data in received if name == "message"]
    assert "".join(map(str, texts)) == "The refund for ord_100055 has not arrived."
    name, timings = received[-1]
    assert name == "done"
    assert 0 <= float(str(timings["ttft_ms"])) <= float(str(timings["total_ms"]))


def test_stream_reports_a_model_failure_inside_the_stream() -> None:
    response = api(BrokenStream("unused")).get("/summarize/stream", params={"ticket_id": PII_TICKET.id})
    assert [name for name, _ in events(response.text)] == ["message", "error"]


def test_stream_of_an_unknown_ticket_is_404() -> None:
    assert api().get("/summarize/stream", params={"ticket_id": 1}).status_code == 404
