"""The assistant from projects 5 and 6, run for many customers at once: tag tickets, draft replies.

Every model call goes through one choke point, `_call`: the spend guard reserves the call's worst case, the
model answers, the real cost is booked, and telemetry writes the span, the metrics and the log line. A new
feature cannot forget any of the four, because there is no other way to reach a model.

`_Metered` is a ChatClient decorator around a real client that routes each `chat` through `_call`, so
llmkit's `complete_json` (which may call twice, to repair) is metered without knowing it.
"""

from __future__ import annotations

import itertools
import time
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from opentelemetry.trace import Span

from helios_ops.cache import AnswerCache
from helios_ops.costs import PriceBook, SpendGuard
from helios_ops.feedback import DraftRecord, FeedbackStore
from helios_ops.routing import RoutingStats, TagAnswer, tag_messages
from helios_ops.telemetry import Telemetry
from llmkit import ChatClient, ChatResult, Message, StructuredOutputError, complete_json


@dataclass(frozen=True)
class Account:
    id: str
    plan: str
    sla_hours: int
    refund_window_days: int = 30


class UnknownCustomer(LookupError):
    pass


@dataclass(frozen=True)
class Tagged:
    label: str
    confidence: float
    model: str
    escalated: bool
    cost_usd: float


@dataclass(frozen=True)
class Draft:
    id: str
    text: str
    model: str
    cached: bool


def draft_messages(account: Account, question: str) -> list[Message]:
    system = (
        "You draft replies for Helios Support agents. Write two to four plain sentences the agent can send. "
        f"The customer's account: {account.id}, plan {account.plan}, first-response SLA {account.sla_hours} "
        f"hours, refund window {account.refund_window_days} days."
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": question}]


def approx_tokens(messages: list[Message]) -> int:
    """About four characters per token for English: good enough to reserve a budget, not to bill."""
    return sum(len(str(m.get("content", ""))) for m in messages) // 4 + 1


@dataclass
class Assistant:
    small: ChatClient  # tags first
    strong: ChatClient  # takes the tags the small model is unsure of
    drafter: ChatClient  # writes reply drafts
    accounts: Mapping[str, Account]
    telemetry: Telemetry
    guard: SpendGuard
    prices: PriceBook = field(default_factory=PriceBook)
    cache: AnswerCache = field(default_factory=AnswerCache)
    feedback: FeedbackStore = field(default_factory=FeedbackStore)
    min_confidence: float = 0.95
    max_output_tokens: int = 1024  # the reservation's worst case per call
    routing: RoutingStats = field(default_factory=RoutingStats)
    _ids: Iterator[int] = field(default_factory=lambda: itertools.count(1))

    def account(self, customer: str) -> Account:
        if customer not in self.accounts:
            raise UnknownCustomer(customer)
        return self.accounts[customer]

    def _estimate(self, model: str, messages: list[Message]) -> float:
        return self.prices.cost(model, approx_tokens(messages), self.max_output_tokens)

    def _call(
        self,
        feature: str,
        customer: str,
        client: ChatClient,
        messages: list[Message],
        parent: Span,
        **opts: Any,
    ) -> ChatResult:
        estimate = self._estimate(client.model, messages)
        with (
            self.guard.spend(customer, feature, estimate) as charge,
            self.telemetry.model_call(feature, customer, client.model, parent) as call,
        ):
            result = client.chat(messages, **opts)
            charge.cost_usd = call.cost_usd = self.prices.cost(
                result.model, result.input_tokens, result.output_tokens
            )
            call.result = result
        return result

    # --- tagging (project 5's router) ---

    def tag(self, customer: str, subject: str, body: str) -> Tagged:
        self.account(customer)
        messages = tag_messages(subject, body)
        with self.telemetry.request("tag", customer) as span:
            small = _Metered(self, "tag", customer, self.small, span)
            try:
                answer, _ = complete_json(small, messages, TagAnswer, repairs=0)
                escalated = answer.confidence < self.min_confidence
            except StructuredOutputError:
                escalated = True
            span.set_attribute("helios.escalated", escalated)
            cost, model = small.cost_usd, self.small.model
            if escalated:
                strong = _Metered(self, "tag", customer, self.strong, span)
                answer, _ = complete_json(strong, messages, TagAnswer)
                cost, model = cost + strong.cost_usd, self.strong.model
            else:
                at_strong_prices = sum(
                    self.prices.cost(self.strong.model, r.input_tokens, r.output_tokens)
                    for r in small.results
                )
                self.routing.savings_usd += at_strong_prices - small.cost_usd
        self.routing.tagged += 1
        self.routing.escalated += escalated
        return Tagged(answer.label, answer.confidence, model, escalated, cost)

    # --- drafting replies (cached per customer) ---

    def _register(self, draft: Draft, customer: str, question: str) -> Draft:
        record = DraftRecord(draft.id, customer, question, draft.text, draft.model, draft.cached)
        self.feedback.register(record)
        return draft

    def _new_id(self) -> str:
        return f"d{next(self._ids):06d}"

    def draft(self, customer: str, question: str) -> Draft:
        account = self.account(customer)
        with self.telemetry.request("draft", customer) as span:
            hit = self.cache.get(customer, question)
            self.telemetry.cache_lookup("draft", hit is not None, span)
            if hit is not None:
                return self._register(Draft(self._new_id(), hit.text, "cache", True), customer, question)
            result = self._call("draft", customer, self.drafter, draft_messages(account, question), span)
        cost = self.prices.cost(result.model, result.input_tokens, result.output_tokens)
        self.cache.put(customer, question, result.text, cost, result.latency_ms)
        return self._register(Draft(self._new_id(), result.text, result.model, False), customer, question)

    def stream_draft(self, customer: str, question: str) -> tuple[str, Iterator[str]]:
        """The draft's id at once (the client needs it to rate the draft) and the text as it is written.
        The unknown-customer and budget checks run here, before the response starts, so they can still be
        an HTTP status; the stream itself reserves the budget again (the check is advisory, the reservation
        is not)."""
        account = self.account(customer)
        messages = draft_messages(account, question)
        self.guard.check(customer, self._estimate(self.drafter.model, messages))
        draft_id = self._new_id()
        return draft_id, self._stream(draft_id, customer, question, messages)

    def _stream(self, draft_id: str, customer: str, question: str, messages: list[Message]) -> Iterator[str]:
        span = self.telemetry.start_request("draft", customer)
        try:
            hit = self.cache.get(customer, question)
            self.telemetry.cache_lookup("draft", hit is not None, span)
            if hit is not None:
                yield hit.text
                self._register(Draft(draft_id, hit.text, "cache", True), customer, question)
                return
            model = self.drafter.model
            parts: list[str] = []
            started = time.perf_counter()
            with (
                self.guard.spend(customer, "draft", self._estimate(model, messages)) as charge,
                self.telemetry.model_call("draft", customer, model, span) as call,
            ):
                for chunk in self.drafter.stream(messages):
                    parts.append(chunk)
                    yield chunk
                text = "".join(parts)
                # A stream reports no token counts: they are estimated from the text.
                result = ChatResult(
                    text=text,
                    model=model,
                    input_tokens=approx_tokens(messages),
                    output_tokens=len(text) // 4 + 1,
                    latency_ms=(time.perf_counter() - started) * 1000,
                )
                charge.cost_usd = call.cost_usd = self.prices.cost(
                    model, result.input_tokens, result.output_tokens
                )
                call.result = result
            self.cache.put(customer, question, text, call.cost_usd, result.latency_ms)
            self._register(Draft(draft_id, text, model, False), customer, question)
        finally:
            span.end()


@dataclass
class _Metered:
    """A ChatClient whose every call goes through Assistant._call (decorator pattern)."""

    assistant: Assistant
    feature: str
    customer: str
    inner: ChatClient
    parent: Span
    results: list[ChatResult] = field(default_factory=list)

    @property
    def model(self) -> str:
        return self.inner.model

    @property
    def cost_usd(self) -> float:
        prices = self.assistant.prices
        return sum(prices.cost(r.model, r.input_tokens, r.output_tokens) for r in self.results)

    def chat(self, messages: list[Message], **opts: Any) -> ChatResult:
        result = self.assistant._call(self.feature, self.customer, self.inner, messages, self.parent, **opts)
        self.results.append(result)
        return result

    def stream(self, messages: list[Message], **opts: Any) -> Iterator[str]:
        raise NotImplementedError("tagging never streams")
