"""Summarise one ticket in one or two sentences, whole or streamed.

The model sees the redacted ticket and writes placeholders back ("a refund for [ORDER_1]"); the agent reads
the restored text ("a refund for ord_100055"). The mapping that makes that possible never leaves this process.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass

from llmkit import ChatClient, ChatResult, Message
from ticket_ai.classify import ticket_text
from ticket_ai.prompts import load_prompt
from ticket_ai.redact import Redactor
from ticket_ai.tickets import Ticket

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Summary:
    text: str  # restored: what the agent reads
    redacted: str  # as the model wrote it: what may be stored or logged
    result: ChatResult


def _prepare(ticket: Ticket, version: str) -> tuple[Redactor, list[Message]]:
    redactor = Redactor()
    redacted = redactor.redact(ticket_text(ticket))
    log.info("summarize ticket=%s account=%s text=%r", ticket.id, ticket.account_id, redacted)
    messages: list[Message] = [
        {"role": "system", "content": load_prompt("summarize", version)},
        {"role": "user", "content": redacted},
    ]
    return redactor, messages


def summarize(client: ChatClient, ticket: Ticket, *, version: str = "v1") -> Summary:
    redactor, messages = _prepare(ticket, version)
    result = client.chat(messages)
    return Summary(text=redactor.restore(result.text), redacted=result.text, result=result)


def stream_summary(client: ChatClient, ticket: Ticket, *, version: str = "v1") -> Iterator[str]:
    """Yield the summary as it is written, placeholders restored even when split across chunks."""
    redactor, messages = _prepare(ticket, version)
    yield from redactor.restore_stream(client.stream(messages))
