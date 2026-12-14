"""Fake model clients for unit tests: scripted answers, and a record of every message sent to them (a spy)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

from ticket_ai.tickets import Ticket

from llmkit import ChatResult, LLMError, Message

# A real seeded ticket (10038) with an email, a phone number and an order id in it.
PII_TICKET = Ticket(
    id=10038,
    account_id="acc_0052",
    subject="Où est mon remboursement ?",
    body="Bonjour,\n\nJ'ai annulé la commande ord_100055 et je souhaite être remboursé. Le remboursement de "
    "ord_100055 n'est toujours pas arrivé.\n\ndavidwilliams@example.com / +1-604-366-0971x1997\n\nMerci",
)
PII_VALUES = ["ord_100055", "davidwilliams@example.com", "+1-604-366-0971x1997"]


def tag_json(label: str = "refund", confidence: float = 0.9, **extra: Any) -> str:
    tag = {"label": label, "priority": "normal", "language": "fr", "confidence": confidence}
    return json.dumps({**tag, **extra})


class FakeClient:
    """Answers each chat with the next scripted reply (the last one repeats); streams `chunks`."""

    def __init__(self, *replies: str, model: str = "fake", chunks: list[str] | None = None) -> None:
        self.model = model
        self.replies = list(replies)
        self.chunks = chunks or []
        self.seen: list[list[Message]] = []

    def chat(self, messages: list[Message], **_: Any) -> ChatResult:
        self.seen.append(messages)
        text = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return ChatResult(text=text, model=self.model, input_tokens=100, output_tokens=20, latency_ms=5.0)

    def stream(self, messages: list[Message], **_: Any) -> Iterator[str]:
        self.seen.append(messages)
        yield from self.chunks

    def sent_text(self) -> str:
        """Everything this client was ever sent, as one string."""
        return "\n".join(str(m.get("content", "")) for conversation in self.seen for m in conversation)


class BrokenStream(FakeClient):
    def stream(self, messages: list[Message], **_: Any) -> Iterator[str]:
        yield "The customer"
        raise LLMError("connection reset")
