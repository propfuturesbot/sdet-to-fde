"""The Ticket model: the one place that says what a Helios ticket looks like.

Every ticket that enters the service (from a sync page or a webhook) goes through `parse_ticket`. The model
forbids unknown fields on purpose: when Helios changes its schema (for example `requester_email` becoming a
`requester` object), the sync must stop with a clear error instead of storing half-empty rows that nobody
notices for weeks. Failing loudly is cheaper than cleaning up silently wrong data.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError, field_validator

Status = Literal["open", "pending", "solved", "closed"]
Priority = Literal["low", "normal", "high", "urgent"]
Channel = Literal["email", "chat", "web", "phone"]


class SchemaDriftError(ValueError):
    """Helios sent a ticket that does not match the shape this service was built against."""


class Ticket(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: int
    account_id: str
    subject: str
    body: str
    status: Status
    priority: Priority
    channel: Channel
    requester_email: str
    language: str
    tags: list[str]
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @field_validator("created_at", "updated_at")
    @classmethod
    def _utc(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)

    def to_api(self) -> dict[str, Any]:
        """The ticket as Helios sends it: times in UTC, ISO 8601 with Z."""
        data = self.model_dump()
        data["created_at"] = iso(self.created_at)
        data["updated_at"] = iso(self.updated_at)
        return data


def iso(dt: datetime) -> str:
    """'2026-12-01T18:00:00Z'. Fixed width, so the strings sort in time order (the store relies on it)."""
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ticket(data: Any) -> Ticket:
    """Validate one ticket from Helios, or raise SchemaDriftError naming every field that is wrong."""
    try:
        return Ticket.model_validate(data)
    except ValidationError as exc:
        ticket_id = data.get("id", "?") if isinstance(data, dict) else "?"
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        raise SchemaDriftError(
            f"Helios ticket {ticket_id} does not match the expected schema ({problems}). "
            "The API may have changed; stopping instead of storing partial data."
        ) from exc
