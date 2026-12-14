"""HTTP API of the assistant in production.

    POST /tag              {subject, body}           -> label, confidence, model, escalated
    POST /draft            {question}                -> {id, text, model, cached}
    POST /draft/stream     {question}                -> server-sent events: text chunks, then `done`
    POST /drafts/{id}/feedback {thumbs_up}            -> 204
    POST /drafts/{id}/sent {text}                    -> {edit_ratio}
    GET  /healthz

**Who is asking** comes from the `X-Customer-Id` header, which the API gateway sets after it has
authenticated the caller; a customer id in the request body would let anyone claim to be anyone.

**Sync handlers on purpose.** The model clients are blocking (httpx.Client). FastAPI runs `def` handlers and
sync stream iterators on a thread pool, so one slow model call blocks one worker thread. The same code in an
`async def` handler would block the event loop, and every other request with it.

**Streaming.** The text goes out as server-sent events as the model writes it; the stream ends with
`event: done` carrying the draft id, the time to first token (`ttft_ms`) and the total time. A failure after
the headers are sent can no longer change the status code, so it travels as `event: error`.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel

from helios_ops.assistant import Assistant, Draft, Tagged, UnknownCustomer
from helios_ops.costs import BudgetExceeded
from llmkit import LLMError

log = logging.getLogger(__name__)


class TagRequest(BaseModel):
    subject: str
    body: str


class DraftRequest(BaseModel):
    question: str


class Rating(BaseModel):
    thumbs_up: bool


class Sent(BaseModel):
    text: str


def sse(data: dict[str, object], event: str | None = None) -> str:
    head = f"event: {event}\n" if event else ""
    return f"{head}data: {json.dumps(data, ensure_ascii=False)}\n\n"


def create_app(assistant: Assistant) -> FastAPI:
    app = FastAPI(title="Helios assistant (operated)")

    @app.exception_handler(UnknownCustomer)
    def unknown_customer(_: Request, exc: UnknownCustomer) -> JSONResponse:
        return JSONResponse({"error": {"code": "unknown_customer", "message": str(exc)}}, status_code=403)

    @app.exception_handler(BudgetExceeded)
    def over_budget(_: Request, exc: BudgetExceeded) -> JSONResponse:
        return JSONResponse({"error": {"code": "budget_exceeded", "message": str(exc)}}, status_code=429)

    @app.exception_handler(LLMError)
    def model_failed(_: Request, exc: LLMError) -> JSONResponse:
        return JSONResponse(
            {"error": {"code": "model_failed", "message": "the model failed"}}, status_code=502
        )

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/tag")
    def tag(body: TagRequest, x_customer_id: str = Header()) -> Tagged:
        return assistant.tag(x_customer_id, body.subject, body.body)

    @app.post("/draft")
    def draft(body: DraftRequest, x_customer_id: str = Header()) -> Draft:
        return assistant.draft(x_customer_id, body.question)

    @app.post("/draft/stream")
    def draft_stream(body: DraftRequest, x_customer_id: str = Header()) -> StreamingResponse:
        draft_id, chunks = assistant.stream_draft(x_customer_id, body.question)
        return StreamingResponse(_events(draft_id, chunks), media_type="text/event-stream")

    @app.post("/drafts/{draft_id}/feedback", status_code=204)
    def feedback(draft_id: str, body: Rating) -> Response:
        if draft_id not in assistant.feedback.drafts:
            raise HTTPException(404, f"draft {draft_id} not found")
        assistant.feedback.rate(draft_id, body.thumbs_up)
        return Response(status_code=204)

    @app.post("/drafts/{draft_id}/sent")
    def sent(draft_id: str, body: Sent) -> dict[str, float]:
        if draft_id not in assistant.feedback.drafts:
            raise HTTPException(404, f"draft {draft_id} not found")
        return {"edit_ratio": assistant.feedback.sent(draft_id, body.text)}

    return app


def _events(draft_id: str, chunks: Iterator[str]) -> Iterator[str]:
    started = time.perf_counter()
    ttft_ms: float | None = None
    try:
        for chunk in chunks:
            if ttft_ms is None:
                ttft_ms = (time.perf_counter() - started) * 1000
            yield sse({"text": chunk})
    except (LLMError, BudgetExceeded) as exc:
        log.warning("stream draft=%s failed: %s", draft_id, type(exc).__name__)
        yield sse({"id": draft_id, "message": "the draft failed; try again"}, event="error")
        return
    total_ms = (time.perf_counter() - started) * 1000
    done = {"id": draft_id, "ttft_ms": round(ttft_ms or total_ms, 1), "total_ms": round(total_ms, 1)}
    yield sse(done, event="done")
