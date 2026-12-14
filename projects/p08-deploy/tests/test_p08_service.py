"""The HTTP service with every dependency faked: probes, answers, logging, and no outbound calls."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from deploy_check import AllowList, OutboundGuard
from fastapi.testclient import TestClient
from helios_deploy.config import Settings
from helios_deploy.service import Runtime, create_app, with_retries
from helios_rag.answer import Answer
from helios_rag.chunk import Chunk

from llmkit import CassetteMiss

QUESTION = "How long is a Helios API access token valid? My email is someone@customer.example"


def chunk(slug: str) -> Chunk:
    return Chunk(
        f"{slug}#0", slug, slug.title(), "API", 1, date(2026, 1, 1), f"/help/{slug}", "", "public", "..."
    )


@dataclass
class FakeAssistant:
    error: Exception | None = None

    def ask(self, question: str, role: str) -> Answer:
        if self.error:
            raise self.error
        return Answer(
            "Tokens are valid for 900 seconds [1].", [chunk("api-getting-started")], [1], refused=False
        )


@dataclass
class FakeStore:
    up: bool = True

    def ping(self) -> None:
        if not self.up:
            raise ConnectionError("storage is down")

    def download_all(self, dest: Path) -> list[Path]:
        return []


@dataclass
class FakeSink:
    events: list[dict[str, Any]] = field(default_factory=list)
    flushed: int = 0

    def emit(self, event: dict[str, Any]) -> None:
        self.events.append(event)

    def flush(self) -> None:
        self.flushed += 1


def client(
    assistant: FakeAssistant | None = None, store: FakeStore | None = None, sink: FakeSink | None = None
) -> TestClient:
    settings = Settings(bucket="docs", log_group="/g", version="1.0.0")
    runtime = Runtime(
        settings, store or FakeStore(), sink or FakeSink(), assistant or FakeAssistant(), documents=53
    )
    return TestClient(create_app(lambda: runtime))


def test_probes() -> None:
    with client() as c:
        assert c.get("/healthz").json() == {"status": "ok"}
        assert c.get("/version").json() == {"version": "1.0.0"}
        assert c.get("/readyz").json() == {"ready": True, "checks": {"storage": True, "documents": True}}


def test_not_ready_while_storage_is_down_but_still_alive() -> None:
    with client(store=FakeStore(up=False)) as c:
        assert c.get("/healthz").status_code == 200  # a restart would not help: do not fail liveness
        ready = c.get("/readyz")
        assert ready.status_code == 503 and ready.json()["checks"]["storage"] is False


def test_an_answer_has_citations_and_the_log_event_has_no_question_text() -> None:
    sink = FakeSink()
    with client(sink=sink) as c:
        body = c.post("/ask", json={"question": QUESTION}).json()
    assert body["citations"] == [
        {
            "n": 1,
            "slug": "api-getting-started",
            "title": "Api-Getting-Started",
            "url": "/help/api-getting-started",
        }
    ]
    [event] = sink.events
    assert event["question_chars"] == len(QUESTION) and event["cited"] == ["api-getting-started"]
    assert "someone@customer.example" not in str(event)
    assert sink.flushed == 1  # flushed on shutdown


def test_a_model_failure_is_a_503_not_a_crash() -> None:
    with client(FakeAssistant(error=CassetteMiss("no recording"))) as c:
        response = c.post("/ask", json={"question": "Something new?"})
    assert response.status_code == 503 and response.json()["error"]["code"] == "model_unavailable"


@pytest.mark.parametrize("body", [{}, {"question": ""}, {"question": "x", "role": "admin"}])
def test_bad_requests_are_rejected(body: dict[str, Any]) -> None:
    with client() as c:
        assert c.post("/ask", json=body).status_code == 422


def test_start_up_retries_storage_with_backoff() -> None:
    attempts: list[int] = []
    waits: list[float] = []

    def flaky() -> str:
        attempts.append(1)
        if len(attempts) < 3:
            raise ConnectionError
        return "ok"

    assert with_retries(flaky, sleep=waits.append) == "ok"
    assert waits == [1, 2]
    with pytest.raises(ConnectionError):
        with_retries(lambda: (_ for _ in ()).throw(ConnectionError()), attempts=2, sleep=waits.append)


@pytest.mark.catches("forbidden-public-call")
def test_answering_makes_no_outbound_call() -> None:
    """The customer forbids calls to public endpoints. The guard refuses (and records) any connection to a
    host not on the allow-list, so a call that fails quietly inside the service still fails this test."""
    guard = OutboundGuard(AllowList.parse(["host.docker.internal:11434"]))
    with guard.active(), client() as c:
        c.post("/ask", json={"question": QUESTION})
    assert guard.blocked == []
