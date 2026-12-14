"""Webhook signing and delivery.

Each delivery is a POST of `{id, type, created_at, data: {ticket}}` with the header
`X-Helios-Signature: t=<unix>,v1=<hex hmac-sha256 of "<t>.<raw body>">` keyed with the webhook's secret.
Delivery is at-least-once: non-2xx answers and network errors are retried up to `max_retries` times with
exponential backoff. The faults `duplicate_webhooks`, `forge_webhooks` and `out_of_order_webhooks`
change this.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import secrets
import uuid
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from helios.api.state import ApiState, iso
from helios.db import Webhook
from helios.faults import Faults

log = logging.getLogger("helios.webhooks")

EVENT_TYPES = ("ticket.created", "ticket.updated")
SIGNATURE_HEADER = "X-Helios-Signature"
FORGED_SECRET = "whsec_this_is_not_your_secret"


def new_secret() -> str:
    return "whsec_" + secrets.token_hex(24)


def sign(secret: str, timestamp: int, raw_body: bytes) -> str:
    """The value of the X-Helios-Signature header."""
    digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + raw_body, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def verify(secret: str, header: str, raw_body: bytes) -> bool:
    """Check a signature header the way a receiver should (constant-time compare)."""
    try:
        parts = dict(p.split("=", 1) for p in header.split(","))
        timestamp = int(parts["t"])
    except (KeyError, ValueError):
        return False
    expected = sign(secret, timestamp, raw_body).split("v1=", 1)[1]
    return hmac.compare_digest(expected, parts.get("v1", ""))


def matches(subscribed: list[str], event_type: str) -> bool:
    return event_type in subscribed or "*" in subscribed or "ticket.*" in subscribed


def build_event(api: ApiState, event_type: str, ticket: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "evt_" + uuid.uuid4().hex[:20],
        "type": event_type,
        "created_at": iso(api.now()),
        "data": {"ticket": ticket},
    }


async def publish(
    api: ApiState, faults: Faults, sessions: sessionmaker[Session], event_type: str, ticket: dict[str, Any]
) -> None:
    """Deliver one ticket event to every matching webhook (run as a background task).

    With `out_of_order_webhooks` on, a `ticket.created` event is held back and only sent after the next event
    (typically the `ticket.updated` that follows it), so receivers see the update first.
    """
    event = build_event(api, event_type, ticket)
    if faults.out_of_order_webhooks and event_type == "ticket.created":
        api.held_events.append(event)
        return
    await _deliver_event(api, faults, sessions, event)
    held, api.held_events = api.held_events, []
    for late in held:
        await _deliver_event(api, faults, sessions, late)


async def _deliver_event(
    api: ApiState, faults: Faults, sessions: sessionmaker[Session], event: dict[str, Any]
) -> None:
    with sessions() as session:
        hooks = [h for h in session.scalars(select(Webhook)).all() if matches(h.events, event["type"])]
    if not hooks:
        return
    raw = json.dumps(event, separators=(",", ":")).encode()
    copies = 2 if faults.duplicate_webhooks else 1
    async with httpx.AsyncClient(transport=api.webhook_transport, timeout=api.webhook_timeout) as client:
        for hook in hooks:
            secret = FORGED_SECRET if faults.forge_webhooks else hook.secret
            for _ in range(copies):
                await _send(api, client, hook, secret, event, raw)


async def _send(
    api: ApiState, client: httpx.AsyncClient, hook: Webhook, secret: str, event: dict[str, Any], raw: bytes
) -> bool:
    for attempt in range(api.max_retries + 1):
        if attempt:
            await asyncio.sleep(api.retry_backoff * 2 ** (attempt - 1))
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "Helios-Webhooks/1.0",
            "X-Helios-Event": event["type"],
            "X-Helios-Delivery": event["id"],
            "X-Helios-Webhook-Id": hook.id,
            SIGNATURE_HEADER: sign(secret, int(api.clock()), raw),
        }
        try:
            response = await client.post(hook.url, content=raw, headers=headers)
        except httpx.HTTPError as exc:
            log.warning("webhook %s attempt %d failed: %s", hook.id, attempt + 1, exc)
            continue
        if response.is_success:
            return True
        log.warning("webhook %s attempt %d answered %d", hook.id, attempt + 1, response.status_code)
    return False
