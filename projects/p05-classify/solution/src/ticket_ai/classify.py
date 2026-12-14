"""Tag one ticket: a topic label from a fixed set, a suggested priority, the language and a confidence.

The label is a `Literal`, so the schema itself rejects a label outside the set. Valid JSON with a made-up
label ("account_access", "other") fails validation, gets one repair turn, and then raises: it can never reach
a dashboard silently.
"""

from __future__ import annotations

import logging
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

from llmkit import ChatClient, ChatResult, Message, complete_json
from ticket_ai.prompts import load_prompt
from ticket_ai.redact import Redactor
from ticket_ai.tickets import Ticket

log = logging.getLogger(__name__)

Label = Literal["login", "sso", "billing", "refund", "integration", "bug", "data", "howto"]
LABELS: tuple[str, ...] = get_args(Label)
Priority = Literal["low", "normal", "high", "urgent"]


class TicketTag(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: Label
    priority: Priority
    language: str = Field(pattern=r"^[a-z]{2}$", description="ISO 639-1 code")
    confidence: float = Field(ge=0, le=1)


def ticket_text(ticket: Ticket) -> str:
    return f"Subject: {ticket.subject}\n\n{ticket.body}"


def classify_messages(redacted_text: str, version: str = "v1") -> list[Message]:
    return [
        {"role": "system", "content": load_prompt("classify", version)},
        {"role": "user", "content": redacted_text},
    ]


def classify(
    client: ChatClient, ticket: Ticket, *, version: str = "v1", repairs: int = 1
) -> tuple[TicketTag, ChatResult]:
    """Redact, then ask. Raises llmkit.StructuredOutputError when no valid tag comes back."""
    redacted = Redactor().redact(ticket_text(ticket))
    log.info("classify ticket=%s account=%s text=%r", ticket.id, ticket.account_id, redacted)
    return complete_json(client, classify_messages(redacted, version), TicketTag, repairs=repairs)
