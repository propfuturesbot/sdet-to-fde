"""Model routing: a small, cheap model tags most tickets; a stronger one takes the hard cases.

"Hard" is decided from the small model's own answer: it failed validation (no repair turn: escalating is the
repair), or its confidence is below a threshold. Self-reported confidence is a weak signal (small models are
often sure and wrong), so the threshold is tuned on the golden set, not guessed; the eval runner shows the
accuracy and the share of tickets escalated for each setting.
"""

from __future__ import annotations

from dataclasses import dataclass

from llmkit import ChatClient, ChatResult, StructuredOutputError
from ticket_ai.classify import TicketTag, classify
from ticket_ai.tickets import Ticket


@dataclass(frozen=True)
class Routed:
    tag: TicketTag
    model: str  # which model's answer this is ("cache" when it was served from the semantic cache)
    escalated: bool
    reason: str  # why it was escalated, or "" when the small model's answer stood
    calls: tuple[ChatResult, ...]  # every model call made, for cost and latency


@dataclass(frozen=True)
class Router:
    small: ChatClient
    strong: ChatClient
    # From the golden set (course/p05/accuracy-report.md): qwen3:1.7b says 0.7-1.0 for everything, right or
    # wrong. Below 0.95 sends 39 of 57 tickets on and lifts accuracy from 93% to 96.5%; 0.6 sends none.
    min_confidence: float = 0.95

    def classify(self, ticket: Ticket) -> Routed:
        try:
            tag, first = classify(self.small, ticket, repairs=0)
        except StructuredOutputError:
            # The failed call's tokens are not returned with the error; at local prices that costs nothing,
            # with a hosted model wrap the client to meter every call.
            return self._escalate(ticket, "invalid answer from the small model", None)
        if tag.confidence < self.min_confidence:
            return self._escalate(ticket, f"low confidence {tag.confidence:.2f}", first)
        return Routed(tag, first.model, escalated=False, reason="", calls=(first,))

    def _escalate(self, ticket: Ticket, reason: str, first: ChatResult | None) -> Routed:
        tag, second = classify(self.strong, ticket)
        calls = (first, second) if first else (second,)
        return Routed(tag, second.model, escalated=True, reason=reason, calls=calls)
