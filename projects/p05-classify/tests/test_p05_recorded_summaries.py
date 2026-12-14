"""Summaries from the real strong model (replayed): short, restored for the agent, stored redacted."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from eval_runner.pii_scanner import scan_text
from fastapi.testclient import TestClient
from ticket_ai.pipeline import TicketAI
from ticket_ai.redact import PLACEHOLDER
from ticket_ai.routing import Router
from ticket_ai.service import create_app
from ticket_ai.summarize import summarize
from ticket_ai.tickets import Ticket

from llmkit import ChatClient

STRONG = "qwen3:4b"
CASSETTE = "summaries.jsonl"
# One seeded ticket per language, plus the hard case with a card number, a phone and an email in it.
TICKET_IDS = ["t10004", "t10116", "t10017", "t10018", "t10098", "t90004"]


def golden_tickets(golden_path: Path) -> dict[str, Ticket]:
    lines = [json.loads(line) for line in golden_path.read_text(encoding="utf-8").splitlines()]
    return {line["id"]: Ticket.model_validate(line["input"]) for line in lines}


@pytest.fixture(scope="module")
def tickets(golden_path: Path) -> list[Ticket]:
    by_id = golden_tickets(golden_path)
    return [by_id[i] for i in TICKET_IDS]


def test_summaries_are_short_and_carry_no_personal_data_to_storage(
    tickets: list[Ticket], recorded: Callable[[str, str], ChatClient]
) -> None:
    client = recorded(CASSETTE, STRONG)
    for ticket in tickets:
        summary = summarize(client, ticket)
        assert 0 < summary.text.count(". ") + 1 <= 3 and len(summary.text) < 400, summary.text
        assert scan_text(summary.redacted) == []
        assert not PLACEHOLDER.search(summary.text)  # every placeholder the model kept was restored


def test_stream_endpoint_replays_a_real_summary(
    tickets: list[Ticket], recorded: Callable[[str, str], ChatClient]
) -> None:
    client = recorded(CASSETTE, STRONG)
    ticket = tickets[2]
    expected = summarize(client, ticket).text

    class Source:
        def get(self, ticket_id: int) -> Ticket | None:
            return ticket if ticket_id == ticket.id else None

        def all(self):  # type: ignore[no-untyped-def]
            yield ticket

    app = create_app(TicketAI(Router(client, client), client), Source())
    body = TestClient(app).get("/summarize/stream", params={"ticket_id": ticket.id}).text
    chunks = [json.loads(line[6:])["text"] for line in body.splitlines() if line.startswith('data: {"text"')]
    assert "".join(chunks).strip() == expected
    assert "event: done" in body
