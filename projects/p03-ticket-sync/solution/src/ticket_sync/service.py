"""The ticket sync service: the synced tickets over HTTP, a sync trigger, and the Helios webhook receiver.

`create_app` takes its collaborators (store, a factory for Helios clients, the webhook secret, the clock) as
arguments, so tests build the app around a temp store and an in-process Helios; `app_from_env` wires the real
ones for `python -m ticket_sync serve`.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from typing import Annotated, Any

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse

from ticket_sync.auth import AuthError
from ticket_sync.client import HelpdeskClient, HelpdeskError
from ticket_sync.config import Config
from ticket_sync.models import SchemaDriftError, Status, parse_ticket
from ticket_sync.store import TicketRepository, TicketStore
from ticket_sync.sync import run_sync
from ticket_sync.webhooks import SignatureError, verify

log = logging.getLogger(__name__)

TICKET_EVENTS = {"ticket.created", "ticket.updated"}


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


def create_app(
    *,
    store: TicketRepository,
    client_factory: Callable[[], HelpdeskClient],
    webhook_secret: str | None,
    clock: Callable[[], float] = time.time,
) -> FastAPI:
    app = FastAPI(title="Ticket sync")

    @app.get("/tickets")
    async def list_tickets(
        status: Status | None = None,
        account_id: str | None = None,
        limit: Annotated[int, Query(ge=1, le=500)] = 100,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> dict[str, Any]:
        tickets = store.list_tickets(status=status, account_id=account_id, limit=limit, offset=offset)
        return {"tickets": [t.to_api() for t in tickets]}

    @app.get("/tickets/{ticket_id}", response_model=None)
    async def get_ticket(ticket_id: int) -> dict[str, Any] | JSONResponse:
        ticket = store.get(ticket_id)
        if ticket is None:
            return error(404, "not_found", f"Ticket {ticket_id} has not been synced")
        return ticket.to_api()

    @app.post("/sync", response_model=None)
    async def sync(full: bool = False) -> dict[str, object] | JSONResponse:
        try:
            async with client_factory() as client:
                return (await run_sync(client, store, full=full)).as_dict()
        except (HelpdeskError, AuthError, SchemaDriftError) as exc:
            log.error("sync failed: %s", exc)
            return error(502, "sync_failed", str(exc))

    @app.post("/webhooks/helios")
    async def helios_webhook(request: Request) -> JSONResponse:
        """Verify, then upsert. Helios delivers at least once and may reorder events, so the same event can
        arrive twice and an old one after a new one: the upsert keeps the newer `updated_at`, and we answer
        200 for a duplicate too (an error would only make Helios send it again)."""
        if not webhook_secret:
            return error(503, "not_configured", "TICKET_SYNC_WEBHOOK_SECRET is not set")
        raw = await request.body()
        try:
            verify(webhook_secret, request.headers.get("X-Helios-Signature"), raw, now=clock())
        except SignatureError as exc:
            log.warning("rejected webhook: %s", exc)
            return error(401, "invalid_signature", str(exc))
        try:
            event = json.loads(raw)
            event_type, ticket_data = event["type"], event["data"]["ticket"]
        except (ValueError, KeyError, TypeError):
            return error(400, "bad_event", "expected {id, type, data: {ticket}}")
        if event_type not in TICKET_EVENTS:
            return JSONResponse({"event_id": event.get("id"), "result": "ignored"})
        try:
            ticket = parse_ticket(ticket_data)
        except SchemaDriftError as exc:
            log.error("webhook %s: %s", event.get("id"), exc)
            return error(422, "schema_drift", str(exc))
        (outcome,) = store.upsert_many([ticket])
        log.info("webhook %s %s ticket %s: %s", event.get("id"), event_type, ticket.id, outcome)
        return JSONResponse({"event_id": event.get("id"), "result": outcome})

    return app


def app_from_env() -> FastAPI:
    config = Config.from_env()
    store = TicketStore(config.db_path)

    def client_factory() -> HelpdeskClient:
        return HelpdeskClient(
            config.helios_url, config.client_id, config.client_secret, page_size=config.page_size
        )

    return create_app(store=store, client_factory=client_factory, webhook_secret=config.webhook_secret)
