"""Quillfield's TMS API (/api/v1): API-key auth, a per-key rate limit, page-number pagination, tracking
events, and one write: reporting an exception on a shipment, with an Idempotency-Key.

One process, data in memory, built from the seed at start-up: every test gets a fresh system. The quirks
are documented in capstone/quillfield/README.md; the planted problems are not (see PLANTED.md).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import FastAPI, Header, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from quillfield import __version__
from quillfield.planted import Planted
from quillfield.world import EXCEPTION_CODES, MOVE_CODES, SEED_END, SHIPPERS, Event, Shipment, World, build

PREFIX = "/api/v1"
DEMO_API_KEYS = ("qf_demo_key_not_real_0001", "qf_demo_key_not_real_0002")  # fake, example only
RATE_LIMIT_PER_MINUTE = 60
MAX_PER_PAGE = 100
PAGE_CAP = 50  # what the server really returns at most (planted: page_cap)

Status = Literal["booked", "in_transit", "out_for_delivery", "delivered", "exception"]
STATUS_BY_CODE: dict[str, Status] = {
    "PU": "in_transit",
    "DP": "in_transit",
    "AR": "in_transit",
    "OD": "out_for_delivery",
    "DL": "delivered",
    **{code: "exception" for code in EXCEPTION_CODES},
}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, headers: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.status, self.code, self.message, self.headers = status, code, message, headers or {}


def error_response(
    status: int, code: str, message: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status, headers=headers)


class ExceptionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Literal["WTH", "DAM", "REF", "ADR", "APT", "MIS"]
    note: str = Field(min_length=1, max_length=500)
    reported_by: str = Field(min_length=1, max_length=100)


@dataclass
class Window:
    start: float
    count: int = 0


@dataclass
class Store:
    """The running system's state. Events are kept per shipment for O(1) lookup by PRO number."""

    world: World
    planted: Planted
    events_by_pro: dict[str, list[Event]] = field(default_factory=dict)
    idempotency: dict[str, tuple[str, Event]] = field(default_factory=dict)
    windows: dict[str, Window] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for event in self.world.events:
            self.events_by_pro.setdefault(event.pro, []).append(event)

    def shipment(self, pro: str) -> Shipment:
        found = self.world.shipments.get(pro)
        if found is None:
            raise ApiError(404, "not_found", f"Shipment {pro} not found")
        return found

    def status(self, pro: str) -> Status:
        events = self.events_by_pro.get(pro, [])
        if not events:
            return "booked"
        if self.planted.status_by_event_id:
            last = max(events, key=lambda e: e.id)
        else:
            last = max(events, key=lambda e: (e.occurred_at, e.id))
        return STATUS_BY_CODE[last.code]


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def shipment_json(store: Store, s: Shipment) -> dict[str, Any]:
    return {
        "pro": s.pro,
        "shipper_id": s.shipper_id,
        "origin": s.origin,
        "destination": s.destination,
        "service": s.service,
        "pieces": s.pieces,
        "weight_kg": s.weight_kg,
        "consignee": s.consignee,
        "consignee_email": s.consignee_email,
        "booked_at": iso(s.booked_at),
        "promised_date": s.promised_date.isoformat(),
        "status": store.status(s.pro),
    }


def event_json(e: Event) -> dict[str, Any]:
    return {
        "id": e.id,
        "pro": e.pro,
        "code": e.code,
        "description": MOVE_CODES.get(e.code) or EXCEPTION_CODES[e.code],
        "terminal": e.terminal,
        "occurred_at": iso(e.occurred_at),
        "received_at": iso(e.received_at),
        "note": e.note,
    }


def create_app(
    planted: Planted | None = None,
    *,
    clock: Callable[[], float] = time.monotonic,
    now: Callable[[], datetime] = lambda: SEED_END,
    api_keys: tuple[str, ...] = DEMO_API_KEYS,
) -> FastAPI:
    """`clock` drives the rate limit and `now` stamps new events: both injectable, so tests own time."""
    planted = planted or Planted.from_env()
    store = Store(build(planted), planted)
    app = FastAPI(title="Quillfield Freight TMS", version=__version__)
    app.state.store = store

    @app.exception_handler(ApiError)
    async def api_error(_: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.status, exc.code, exc.message, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0]
        where = ".".join(str(p) for p in first["loc"][1:])
        return error_response(422, "validation_error", f"{where}: {first['msg']}")

    @app.middleware("http")
    async def auth_and_rate_limit(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Every /api/v1 call needs X-Api-Key; each key gets RATE_LIMIT_PER_MINUTE calls per fixed window."""
        if not request.url.path.startswith(PREFIX):
            return await call_next(request)
        key = request.headers.get("x-api-key", "")
        if key not in api_keys:
            return error_response(401, "invalid_api_key", "Send a valid X-Api-Key header")
        moment = clock()
        window = store.windows.get(key)
        if window is None or moment >= window.start + 60:
            window = store.windows[key] = Window(start=moment)
        window.count += 1
        remaining = max(0, RATE_LIMIT_PER_MINUTE - window.count)
        headers = {"X-RateLimit-Limit": str(RATE_LIMIT_PER_MINUTE), "X-RateLimit-Remaining": str(remaining)}
        if window.count > RATE_LIMIT_PER_MINUTE:
            wait = max(1, math.ceil(window.start + 60 - moment))
            retry_after = wait * 1000 if planted.retry_after_ms else wait
            return error_response(
                429, "rate_limited", "Too many requests", headers | {"Retry-After": str(retry_after)}
            )
        response = await call_next(request)
        response.headers.update(headers)
        return response

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get(f"{PREFIX}/shippers")
    def shippers() -> dict[str, Any]:
        return {"shippers": [{"id": k, "name": v} for k, v in SHIPPERS.items()]}

    @app.get(f"{PREFIX}/exception-codes")
    def exception_codes() -> dict[str, Any]:
        return {"codes": [{"code": k, "description": v} for k, v in EXCEPTION_CODES.items()]}

    @app.get(f"{PREFIX}/shipments")
    def list_shipments(
        page: Annotated[int, Query(ge=1)] = 1,
        per_page: Annotated[int, Query(ge=1, le=MAX_PER_PAGE)] = 25,
        shipper_id: str | None = None,
        status: Status | None = None,
    ) -> dict[str, Any]:
        rows = sorted(store.world.shipments.values(), key=lambda s: s.pro)
        if shipper_id:
            rows = [s for s in rows if s.shipper_id == shipper_id]
        if status:
            rows = [s for s in rows if store.status(s.pro) == status]
        served = min(per_page, PAGE_CAP) if planted.page_cap else per_page
        start = (page - 1) * served
        return {
            "shipments": [shipment_json(store, s) for s in rows[start : start + served]],
            "page": page,
            "per_page": per_page if planted.page_cap else served,
            "total": len(rows),
            "total_pages": math.ceil(len(rows) / (per_page if planted.page_cap else served)),
        }

    @app.get(f"{PREFIX}/shipments/{{pro}}")
    def get_shipment(pro: str) -> dict[str, Any]:
        return shipment_json(store, store.shipment(pro))

    @app.get(f"{PREFIX}/shipments/{{pro}}/events")
    def list_events(pro: str) -> dict[str, Any]:
        store.shipment(pro)
        return {
            "events": [event_json(e) for e in sorted(store.events_by_pro.get(pro, []), key=lambda e: e.id)]
        }

    @app.post(f"{PREFIX}/shipments/{{pro}}/exceptions", status_code=201)
    def report_exception(
        pro: str,
        body: ExceptionCreate,
        idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=100)],
    ) -> JSONResponse:
        shipment = store.shipment(pro)
        request_hash = hashlib.sha256(
            json.dumps([pro, body.model_dump()], sort_keys=True).encode()
        ).hexdigest()
        if idempotency_key in store.idempotency:
            first_hash, first = store.idempotency[idempotency_key]
            if first_hash != request_hash and not planted.idempotency_ignores_body:
                raise ApiError(409, "idempotency_conflict", "This Idempotency-Key was used with another body")
            return JSONResponse(event_json(first), headers={"Idempotent-Replayed": "true"})
        moment = now()
        event = Event(
            id=len(store.world.events) + 1,  # ids are 1..n with no gaps
            pro=pro,
            code=body.code,
            terminal=shipment.destination,
            occurred_at=moment,
            received_at=moment,
            note=f"{body.note} (reported by {body.reported_by})",
        )
        store.world.events.append(event)
        store.events_by_pro.setdefault(pro, []).append(event)
        store.idempotency[idempotency_key] = (request_hash, event)
        return JSONResponse(event_json(event), status_code=201)

    return app


def serve() -> None:
    import uvicorn

    uvicorn.run(create_app(), host="127.0.0.1", port=int(os.environ.get("QUILLFIELD_PORT", "8100")))
