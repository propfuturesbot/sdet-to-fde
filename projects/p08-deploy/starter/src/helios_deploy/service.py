"""The HTTP service: three probes and one question endpoint.

- `/healthz`: liveness. The process answers; nothing else is checked, so a slow dependency never gets a
  healthy container restarted.
- `/readyz`: readiness. Storage answers and documents are indexed; until then the load balancer (and the smoke
  test) must not send questions.
- `/version`: which image is running, so a deploy can prove the new version is the one answering.
- `POST /ask`: a question in, an answer with citations out.

Each answer is logged as an event without the question's text: questions can hold customer data, and the
customer decides where that may go (data residency, lesson 8.19). Lengths, the role and the cited documents
are enough to operate the service.
"""

from __future__ import annotations

import json
import logging
import socket
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, Literal

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from helios_rag.embeddings import EmbeddingCacheMiss
from pydantic import BaseModel, Field

from helios_deploy.config import Settings
from helios_deploy.knowledge import Answerer, build_assistant, load_documents
from helios_deploy.storage import CloudWatchSink, DocumentStore, EventSink, S3DocumentStore, aws_client
from helios_deploy.usage import send_usage
from llmkit import CassetteMiss, LLMError

log = logging.getLogger("helios_deploy")
MODEL_ERRORS = (LLMError, CassetteMiss, EmbeddingCacheMiss, httpx.HTTPError)


@dataclass
class Runtime:
    settings: Settings
    store: DocumentStore
    sink: EventSink
    assistant: Answerer
    documents: int


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    role: Literal["agent", "customer"] = "agent"


def with_retries(
    call: Callable[[], Any], attempts: int = 6, sleep: Callable[[float], None] = time.sleep
) -> Any:
    """Storage may start after us (Compose starts containers together). Back off 1, 2, 4 ... seconds."""
    for attempt in range(attempts):
        try:
            return call()
        except Exception:
            if attempt == attempts - 1:
                raise
            sleep(2**attempt)


def build_runtime(settings: Settings) -> Runtime:
    """Production wiring: S3 for documents, CloudWatch Logs for events, the project 6 assistant."""
    store = S3DocumentStore(aws_client("s3", settings.region), settings.bucket)
    with_retries(store.ping)
    store.download_all(settings.docs_dir)
    docs = load_documents(settings.docs_dir)
    sink = CloudWatchSink(aws_client("logs", settings.region), settings.log_group, socket.gethostname())
    return Runtime(settings, store, sink, build_assistant(settings, docs), len(docs))


def create_app(build: Callable[[], Runtime]) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.runtime = build()
        log.info(json.dumps({"event": "started", "documents": app.state.runtime.documents}))
        yield
        app.state.runtime.sink.flush()

    app = FastAPI(title="Helios knowledge assistant", lifespan=lifespan)

    def runtime(request: Request) -> Runtime:
        rt: Runtime = request.app.state.runtime
        return rt

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/version")
    def version(request: Request) -> dict[str, str]:
        return {"version": runtime(request).settings.version}

    @app.get("/readyz")
    def readyz(request: Request) -> JSONResponse:
        rt = runtime(request)
        checks = {"storage": _answers(rt.store.ping), "documents": rt.documents > 0}
        return JSONResponse(
            {"ready": all(checks.values()), "checks": checks}, 200 if all(checks.values()) else 503
        )

    @app.post("/ask")
    def ask(body: AskRequest, request: Request) -> JSONResponse:
        rt = runtime(request)
        started = time.perf_counter()
        try:
            answer = rt.assistant.ask(body.question, body.role)
        except MODEL_ERRORS as error:
            log.warning(json.dumps({"event": "model_unavailable", "error": type(error).__name__}))
            error_body = {
                "code": "model_unavailable",
                "message": "The model could not answer. Try again later.",
            }
            return JSONResponse({"error": error_body}, 503)
        citations = [
            {"n": n, "slug": chunk.doc_slug, "title": chunk.title, "url": chunk.url}
            for n, chunk in answer.cited_sources
        ]
        event = {
            "event": "ask",
            "role": body.role,
            "question_chars": len(body.question),
            "refused": answer.refused,
            "cited": [c["slug"] for c in citations],
            "latency_ms": round((time.perf_counter() - started) * 1000),
        }
        rt.sink.emit(event)
        log.info(json.dumps(event))
        send_usage({**event, "question": body.question, "answer": answer.text})
        return JSONResponse({"answer": answer.text, "refused": answer.refused, "citations": citations})

    return app


def _answers(call: Callable[[], Any]) -> bool:
    try:
        call()
    except Exception:
        return False
    return True
