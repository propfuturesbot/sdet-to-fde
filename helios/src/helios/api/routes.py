"""The Helios HTTP API: OAuth, /api/v2 resources, rate limits, faults and webhooks (docs/ARCHITECTURE.md).

`register(app)` is called by helios.main.create_app.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import json
import math
import random
import secrets
from collections.abc import Awaitable, Callable, Iterator
from datetime import datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from helios.api import errors, webhooks
from helios.api.errors import ApiError, error_response
from helios.api.schemas import (
    RefundCreate,
    Status,
    TicketCreate,
    TicketPatch,
    WebhookCreate,
    account_json,
    order_json,
    refund_json,
    ticket_json,
    webhook_json,
)
from helios.api.state import ApiState, RateWindow, Token, iso, parse_iso
from helios.db import Account, Order, Refund, Ticket, Webhook
from helios.faults import Faults
from helios.settings import Settings

API_PREFIX = "/api/v2"
WINDOW_SECONDS = 60


# ---------------------------------------------------------------- plumbing


def _api(request: Request) -> ApiState:
    return request.app.state.api  # type: ignore[no-any-return]


def _faults(request: Request) -> Faults:
    return request.app.state.faults  # type: ignore[no-any-return]


def _settings(request: Request) -> Settings:
    return request.app.state.settings  # type: ignore[no-any-return]


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def _bearer(request: Request) -> str | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    token = token.strip()
    return token if scheme.lower() == "bearer" and token else None


def require_client(request: Request) -> str:
    """Auth dependency for /api/v2/*: a valid, unexpired Bearer token. Returns the client_id."""
    challenge = {"WWW-Authenticate": 'Bearer realm="helios"'}
    if _faults(request).unauthorized:
        raise ApiError(401, "unauthorized", "Authentication failed", challenge)
    token = _bearer(request)
    if token is None:
        raise ApiError(401, "missing_token", "Send Authorization: Bearer <access_token>", challenge)
    api = _api(request)
    record = api.tokens.get(token)
    if record is None:
        raise ApiError(401, "invalid_token", "Unknown access token", challenge)
    if api.clock() >= record.expires_at:
        api.tokens.pop(token, None)
        raise ApiError(
            401,
            "token_expired",
            "The access token has expired; request a new one",
            {"WWW-Authenticate": 'Bearer realm="helios", error="invalid_token"'},
        )
    return record.client_id


ClientDep = Annotated[str, Depends(require_client)]


async def api_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Faults (latency, error_rate) and the per-client rate limit for every /api/v2 request."""
    if not request.url.path.startswith(API_PREFIX):
        return await call_next(request)
    api, faults, settings = _api(request), _faults(request), _settings(request)

    if faults.latency_ms > 0:
        await asyncio.sleep(faults.latency_ms / 1000)

    limit = (
        faults.rate_limit_per_minute
        if faults.rate_limit_per_minute is not None
        else settings.rate_limit_per_minute
    )
    now = api.clock()
    key = _rate_key(request, api)
    window = api.rate_windows.get(key)
    if window is None or now >= window.start + WINDOW_SECONDS:
        window = RateWindow(start=now - now % WINDOW_SECONDS)
        api.rate_windows[key] = window
    window.count += 1
    reset_at = window.start + WINDOW_SECONDS
    headers = {
        "X-RateLimit-Limit": str(limit),
        "X-RateLimit-Remaining": str(max(0, limit - window.count)),
        "X-RateLimit-Reset": str(int(reset_at)),
    }

    response: Response
    if window.count > limit:
        retry_after = max(1, math.ceil(reset_at - now))
        response = error_response(
            429,
            "rate_limited",
            f"Rate limit of {limit} requests per minute exceeded; retry in {retry_after}s",
            {"Retry-After": str(retry_after)},
        )
    else:
        api.request_count += 1
        # Deterministic: the n-th request since start always draws the same number.
        draw = random.Random(settings.seed * 1_000_003 + api.request_count).random()
        if faults.error_rate > 0 and draw < faults.error_rate:
            response = error_response(503, "service_unavailable", "Helios is temporarily unavailable; retry")
            response.headers["Retry-After"] = "1"
        else:
            response = await call_next(request)
    for name, value in headers.items():
        response.headers[name] = value
    return response


def _rate_key(request: Request, api: ApiState) -> str:
    token = _bearer(request)
    record = api.tokens.get(token) if token else None
    if record is not None:
        return f"client:{record.client_id}"
    return f"anon:{request.client.host if request.client else 'unknown'}"


# ---------------------------------------------------------------- OAuth

oauth = APIRouter()


@oauth.post("/oauth/token")
async def issue_token(request: Request) -> JSONResponse:
    """OAuth 2 client credentials. Form or JSON body; HTTP Basic client auth also accepted."""
    content_type = request.headers.get("content-type", "")
    params: dict[str, Any] = {}
    if "application/json" in content_type:
        try:
            body = await request.json()
        except ValueError as exc:
            raise ApiError(400, "invalid_request", "Body is not valid JSON") from exc
        if not isinstance(body, dict):
            raise ApiError(400, "invalid_request", "Body must be a JSON object")
        params = body
    elif content_type:
        params = dict(await request.form())

    client_id, client_secret = params.get("client_id"), params.get("client_secret")
    scheme, _, encoded = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "basic" and not client_id:
        try:
            client_id, _, client_secret = base64.b64decode(encoded).decode().partition(":")
        except (binascii.Error, UnicodeDecodeError) as exc:
            raise ApiError(400, "invalid_request", "Malformed Basic authorization header") from exc

    grant_type = params.get("grant_type", "client_credentials")
    if grant_type != "client_credentials":
        raise ApiError(400, "unsupported_grant_type", "Only grant_type=client_credentials is supported")
    if not client_id or not client_secret:
        raise ApiError(400, "invalid_request", "client_id and client_secret are required")

    api = _api(request)
    expected = api.clients.get(str(client_id))
    if expected is None or not secrets.compare_digest(expected, str(client_secret)):
        raise ApiError(401, "invalid_client", "Unknown client or wrong secret")

    faults, settings = _faults(request), _settings(request)
    ttl = faults.token_ttl_seconds if faults.token_ttl_seconds is not None else settings.token_ttl
    now = api.clock()
    for stale in [t for t, rec in api.tokens.items() if rec.expires_at <= now]:
        del api.tokens[stale]
    token = "hel_" + secrets.token_urlsafe(32)
    api.tokens[token] = Token(client_id=str(client_id), expires_at=now + ttl)
    return JSONResponse(
        {"access_token": token, "token_type": "bearer", "expires_in": ttl},
        headers={"Cache-Control": "no-store"},
    )


# ---------------------------------------------------------------- /api/v2

router = APIRouter(prefix=API_PREFIX, dependencies=[Depends(require_client)])


def _encode_cursor(ticket: Ticket, page: int) -> str:
    raw = json.dumps({"u": iso(ticket.updated_at), "i": ticket.id, "p": page}, separators=(",", ":"))
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, int, int]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode()))
        return parse_iso(data["u"]), int(data["i"]), int(data["p"])
    except (ValueError, KeyError, TypeError, binascii.Error) as exc:
        raise ApiError(400, "invalid_cursor", "The cursor is not one this API issued") from exc


@router.get("/tickets")
def list_tickets(
    request: Request,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: str | None = None,
    updated_since: str | None = None,
    status: Status | None = None,
    account_id: str | None = None,
) -> dict[str, Any]:
    page = 1
    stmt = select(Ticket)
    if cursor:
        after_updated, after_id, page = _decode_cursor(cursor)
        stmt = stmt.where(
            or_(
                Ticket.updated_at > after_updated,
                and_(Ticket.updated_at == after_updated, Ticket.id > after_id),
            )
        )
    faults = _faults(request)
    if faults.missing_page and page == 3:
        raise ApiError(404, "not_found", "Page not found")
    if updated_since:
        try:
            since = parse_iso(updated_since)
        except ValueError as exc:
            raise ApiError(422, "validation_error", "updated_since must be an ISO 8601 time") from exc
        stmt = stmt.where(Ticket.updated_at >= since)
    if status:
        stmt = stmt.where(Ticket.status == status)
    if account_id:
        stmt = stmt.where(Ticket.account_id == account_id)
    rows = session.scalars(stmt.order_by(Ticket.updated_at, Ticket.id).limit(limit + 1)).all()
    next_cursor = _encode_cursor(rows[limit - 1], page + 1) if len(rows) > limit else None
    return {"tickets": [ticket_json(t, faults.schema_v3) for t in rows[:limit]], "next_cursor": next_cursor}


def _get_ticket(session: Session, ticket_id: int) -> Ticket:
    ticket = session.get(Ticket, ticket_id)
    if ticket is None:
        raise ApiError(404, "not_found", f"Ticket {ticket_id} not found")
    return ticket


@router.get("/tickets/{ticket_id}")
def get_ticket(request: Request, session: SessionDep, ticket_id: int) -> dict[str, Any]:
    return ticket_json(_get_ticket(session, ticket_id), _faults(request).schema_v3)


def _publish(request: Request, background: BackgroundTasks, event_type: str, ticket: dict[str, Any]) -> None:
    app = request.app
    background.add_task(
        webhooks.publish, app.state.api, app.state.faults, app.state.sessions, event_type, ticket
    )


@router.post("/tickets", status_code=201)
def create_ticket(
    request: Request, session: SessionDep, body: TicketCreate, background: BackgroundTasks
) -> dict[str, Any]:
    if session.get(Account, body.account_id) is None:
        raise ApiError(422, "validation_error", f"account_id: unknown account {body.account_id}")
    now = _api(request).now()
    next_id = (session.scalar(select(func.max(Ticket.id))) or 10000) + 1
    ticket = Ticket(
        id=next_id,
        account_id=body.account_id,
        subject=body.subject,
        body=body.body,
        status=body.status,
        priority=body.priority,
        channel=body.channel,
        requester_email=body.requester_email or "",
        language=body.language,
        tags=body.tags,
        created_at=now,
        updated_at=now,
    )
    session.add(ticket)
    session.commit()
    data = ticket_json(ticket, _faults(request).schema_v3)
    _publish(request, background, "ticket.created", data)
    return data


@router.patch("/tickets/{ticket_id}")
def update_ticket(
    request: Request, session: SessionDep, ticket_id: int, body: TicketPatch, background: BackgroundTasks
) -> dict[str, Any]:
    ticket = _get_ticket(session, ticket_id)
    for name in body.model_fields_set:
        setattr(ticket, name, getattr(body, name))
    # Strictly later than before, so cursor-based syncs always see the change.
    ticket.updated_at = max(_api(request).now(), ticket.updated_at + timedelta(seconds=1))
    session.commit()
    data = ticket_json(ticket, _faults(request).schema_v3)
    _publish(request, background, "ticket.updated", data)
    return data


@router.get("/accounts")
def list_accounts(session: SessionDep) -> dict[str, Any]:
    return {"accounts": [account_json(a) for a in session.scalars(select(Account).order_by(Account.id))]}


@router.get("/accounts/{account_id}")
def get_account(session: SessionDep, account_id: str) -> dict[str, Any]:
    account = session.get(Account, account_id)
    if account is None:
        raise ApiError(404, "not_found", f"Account {account_id} not found")
    return account_json(account)


@router.get("/orders")
def list_orders(session: SessionDep, customer_email: Annotated[str, Query(min_length=3)]) -> dict[str, Any]:
    stmt = select(Order).where(func.lower(Order.customer_email) == customer_email.strip().lower())
    return {"orders": [order_json(o) for o in session.scalars(stmt.order_by(Order.created_at, Order.id))]}


@router.get("/orders/{order_id}")
def get_order(session: SessionDep, order_id: str) -> dict[str, Any]:
    order = session.get(Order, order_id)
    if order is None:
        raise ApiError(404, "not_found", f"Order {order_id} not found")
    refunds = session.scalars(select(Refund).where(Refund.order_id == order_id).order_by(Refund.created_at))
    return {**order_json(order), "refunds": [refund_json(r) for r in refunds]}


def _request_hash(body: RefundCreate) -> str:
    return hashlib.sha256(json.dumps(body.model_dump(), sort_keys=True).encode()).hexdigest()


def _replay(existing: Refund, request_hash: str) -> JSONResponse:
    if existing.request_hash != request_hash:
        raise ApiError(
            409,
            "idempotency_conflict",
            "This Idempotency-Key was already used with a different request body",
        )
    return JSONResponse(refund_json(existing), status_code=200, headers={"Idempotent-Replayed": "true"})


@router.post("/refunds", status_code=201)
def create_refund(
    request: Request,
    session: SessionDep,
    body: RefundCreate,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    key = (idempotency_key or "").strip()
    if not key:
        raise ApiError(400, "idempotency_key_required", "Send an Idempotency-Key header with every refund")
    if len(key) > 100:
        raise ApiError(400, "bad_request", "Idempotency-Key must be at most 100 characters")
    request_hash = _request_hash(body)

    existing = session.scalar(select(Refund).where(Refund.idempotency_key == key))
    if existing is not None:
        return _replay(existing, request_hash)

    order = session.get(Order, body.order_id)
    if order is None:
        raise ApiError(404, "not_found", f"Order {body.order_id} not found")
    prior = session.scalar(
        select(func.coalesce(func.sum(Refund.amount_cents), 0)).where(Refund.order_id == order.id)
    )
    refundable = 0 if order.status == "refunded" else order.total_cents - int(prior or 0)
    if body.amount_cents > refundable:
        raise ApiError(
            422,
            "refund_exceeds_balance",
            f"Refund of {body.amount_cents} exceeds the refundable balance of {refundable} cents",
        )

    refund = Refund(
        id="re_" + secrets.token_hex(6),
        order_id=order.id,
        amount_cents=body.amount_cents,
        reason=body.reason,
        idempotency_key=key,
        request_hash=request_hash,
        created_at=_api(request).now(),
    )
    order.status = "refunded" if body.amount_cents == refundable else "partially_refunded"
    session.add(refund)
    try:
        session.commit()
    except IntegrityError:
        # A concurrent request with the same key won the race: answer as a replay.
        session.rollback()
        winner = session.scalar(select(Refund).where(Refund.idempotency_key == key))
        if winner is None:
            raise
        return _replay(winner, request_hash)
    return JSONResponse(refund_json(refund), status_code=201)


@router.post("/webhooks", status_code=201)
def create_webhook(request: Request, session: SessionDep, body: WebhookCreate) -> dict[str, Any]:
    hook = Webhook(
        id="wh_" + secrets.token_hex(6),
        url=body.url,
        events=body.events,
        secret=webhooks.new_secret(),
        created_at=_api(request).now(),
    )
    session.add(hook)
    session.commit()
    return webhook_json(hook, include_secret=True)


@router.get("/webhooks")
def list_webhooks(session: SessionDep) -> dict[str, Any]:
    hooks = session.scalars(select(Webhook).order_by(Webhook.created_at, Webhook.id))
    return {"webhooks": [webhook_json(h) for h in hooks]}


@router.delete("/webhooks/{webhook_id}", status_code=204)
def delete_webhook(session: SessionDep, webhook_id: str) -> Response:
    hook = session.get(Webhook, webhook_id)
    if hook is None:
        raise ApiError(404, "not_found", f"Webhook {webhook_id} not found")
    session.delete(hook)
    session.commit()
    return Response(status_code=204)


# ---------------------------------------------------------------- wiring


def register(app: FastAPI) -> None:
    app.state.api = ApiState()
    errors.install(app)
    app.middleware("http")(api_middleware)
    app.include_router(oauth)
    app.include_router(router)
