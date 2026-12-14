"""HTTP API: POST /classify, POST /summarize, GET /summarize/stream?ticket_id= (server-sent events).

The streaming route takes a ticket id, not the ticket text: a GET's query string ends up in access logs, proxy
logs and browser history, so personal data must never travel in a URL. The service looks the ticket up itself.

Time to first token (TTFT) is how fast a streamed answer *feels*; total time is how long it takes. Both are
measured from the moment the request is handled and sent as the stream's last event (and logged).
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from llmkit import LLMError
from ticket_ai.classify import TicketTag
from ticket_ai.pipeline import TicketAI
from ticket_ai.tickets import Ticket, TicketSource

log = logging.getLogger(__name__)


class ClassifyResponse(BaseModel):
    tag: TicketTag
    model: str
    escalated: bool
    reason: str


class SummaryResponse(BaseModel):
    summary: str
    model: str
    latency_ms: float


def sse(data: dict[str, object], event: str | None = None) -> str:
    """One server-sent event. The payload is JSON, so newlines in the text cannot break the framing."""
    head = f"event: {event}\n" if event else ""
    return f"{head}data: {json.dumps(data, ensure_ascii=False)}\n\n"


def create_app(ai: TicketAI, tickets: TicketSource) -> FastAPI:
    app = FastAPI(title="Helios ticket AI")

    @app.post("/classify")
    def classify(ticket: Ticket) -> ClassifyResponse:
        routed = ai.tag(ticket)
        return ClassifyResponse(
            tag=routed.tag, model=routed.model, escalated=routed.escalated, reason=routed.reason
        )

    @app.post("/summarize")
    def summarize(ticket: Ticket) -> SummaryResponse:
        summary = ai.summarize(ticket)
        return SummaryResponse(
            summary=summary.text, model=summary.result.model, latency_ms=summary.result.latency_ms
        )

    @app.get("/summarize/stream")
    def summarize_stream(ticket_id: int) -> StreamingResponse:
        ticket = tickets.get(ticket_id)
        if ticket is None:
            raise HTTPException(404, f"ticket {ticket_id} not found")
        return StreamingResponse(_events(ai, ticket), media_type="text/event-stream")

    return app


def _events(ai: TicketAI, ticket: Ticket) -> Iterator[str]:
    started = time.perf_counter()
    ttft_ms: float | None = None
    try:
        for chunk in ai.stream_summary(ticket):
            if ttft_ms is None:
                ttft_ms = (time.perf_counter() - started) * 1000
            yield sse({"text": chunk})
    except LLMError as exc:  # headers are already sent: the error has to travel inside the stream
        log.warning("stream ticket=%s failed: %s", ticket.id, exc)
        yield sse({"message": "the model failed; try again"}, event="error")
        return
    total_ms = (time.perf_counter() - started) * 1000
    log.info("stream ticket=%s ttft_ms=%.1f total_ms=%.1f", ticket.id, ttft_ms or total_ms, total_ms)
    yield sse({"ttft_ms": round(ttft_ms or total_ms, 1), "total_ms": round(total_ms, 1)}, event="done")
