"""Request bodies (validated with Pydantic) and the JSON shapes the API returns."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from helios.api.state import iso
from helios.db import Account, Order, Refund, Ticket, Webhook

Status = Literal["open", "pending", "solved", "closed"]
Priority = Literal["low", "normal", "high", "urgent"]
Channel = Literal["email", "chat", "web", "phone"]

EMAIL_HINT = "must be an email address"


def _check_email(value: str) -> str:
    value = value.strip()
    local, at, domain = value.partition("@")
    if not (local and at and "." in domain and " " not in value):
        raise ValueError(EMAIL_HINT)
    return value


def _clean_tags(tags: list[str]) -> list[str]:
    out: list[str] = []
    for tag in tags:
        tag = tag.strip().lower()
        if not tag:
            raise ValueError("tags must not be empty")
        if tag not in out:
            out.append(tag)
    return out


class Requester(BaseModel):
    email: str
    name: str | None = None


class TicketCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: str = Field(min_length=1, max_length=16)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=20_000)
    requester_email: str | None = None
    # Accepted too, so a client written against schema v3 can create tickets.
    requester: Requester | None = None
    status: Status = "open"
    priority: Priority = "normal"
    channel: Channel = "web"
    language: str = Field(default="en", min_length=2, max_length=8)
    tags: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("tags")
    @classmethod
    def _tags(cls, v: list[str]) -> list[str]:
        return _clean_tags(v)

    @model_validator(mode="after")
    def _requester(self) -> TicketCreate:
        email = self.requester_email or (self.requester.email if self.requester else None)
        if not email:
            raise ValueError("requester_email is required")
        self.requester_email = _check_email(email)
        return self


class TicketPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Status | None = None
    priority: Priority | None = None
    tags: list[str] | None = Field(default=None, max_length=20)

    @field_validator("tags")
    @classmethod
    def _tags(cls, v: list[str] | None) -> list[str] | None:
        return None if v is None else _clean_tags(v)

    @model_validator(mode="after")
    def _not_empty(self) -> TicketPatch:
        if not self.model_fields_set:
            raise ValueError("send at least one of status, priority, tags")
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"{name} must not be null")
        return self


class RefundCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: str = Field(min_length=1, max_length=16)
    amount_cents: int = Field(gt=0)
    reason: str = Field(default="", max_length=200)


class WebhookCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1, max_length=500)
    events: list[str] = Field(min_length=1)

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        if not v.startswith(("http://", "https://")):
            raise ValueError("url must start with http:// or https://")
        return v

    @field_validator("events")
    @classmethod
    def _events(cls, v: list[str]) -> list[str]:
        allowed = {"ticket.created", "ticket.updated", "ticket.*", "*"}
        unknown = [e for e in v if e not in allowed]
        if unknown:
            raise ValueError(f"unknown events {unknown}; use ticket.created, ticket.updated or ticket.*")
        return list(dict.fromkeys(v))


def ticket_json(t: Ticket, schema_v3: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": t.id,
        "account_id": t.account_id,
        "subject": t.subject,
        "body": t.body,
        "status": t.status,
        "priority": t.priority,
        "channel": t.channel,
        "requester_email": t.requester_email,
        "language": t.language,
        "tags": list(t.tags or []),
        "created_at": iso(t.created_at),
        "updated_at": iso(t.updated_at),
    }
    if schema_v3:
        email = data.pop("requester_email")
        data = {**data, "requester": {"email": email}}
    return data


def account_json(a: Account) -> dict[str, Any]:
    return {
        "id": a.id,
        "name": a.name,
        "plan": a.plan,
        "region": a.region,
        "timezone": a.timezone,
        "created_at": iso(a.created_at),
    }


def order_json(o: Order) -> dict[str, Any]:
    return {
        "id": o.id,
        "account_id": o.account_id,
        "customer_email": o.customer_email,
        "items": o.items,
        "total_cents": o.total_cents,
        "currency": o.currency,
        "status": o.status,
        "created_at": iso(o.created_at),
    }


def refund_json(r: Refund) -> dict[str, Any]:
    return {
        "id": r.id,
        "order_id": r.order_id,
        "amount_cents": r.amount_cents,
        "reason": r.reason,
        "idempotency_key": r.idempotency_key,
        "created_at": iso(r.created_at),
    }


def webhook_json(w: Webhook, include_secret: bool = False) -> dict[str, Any]:
    data: dict[str, Any] = {"id": w.id, "url": w.url, "events": w.events, "created_at": iso(w.created_at)}
    if include_secret:
        data["secret"] = w.secret
    return data
