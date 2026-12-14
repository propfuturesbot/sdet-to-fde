"""The request path: retrieve policy passages, pick a compliant model, check the budget, draft, log.

Every way out that is not a draft is a hand-off to a claims handler, never a call that breaks a rule.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal, Protocol

from interview.task3_design.budget import BudgetGuard
from interview.task3_design.constraints import Constraints, Endpoint, NoCompliantEndpoint, choose_endpoint
from interview.task3_design.redact import redact

MAX_OUTPUT_TOKENS = 400


class LanguageModel(Protocol):
    def complete(self, prompt: str, max_tokens: int) -> str: ...


@dataclass(frozen=True)
class Passage:
    doc_id: str
    text: str


@dataclass(frozen=True)
class Draft:
    status: Literal["drafted", "queued_for_human"]
    text: str
    citations: tuple[str, ...] = ()
    endpoint: str | None = None


@dataclass
class KeywordIndex:
    """A tiny in-memory retriever standing in for the real vector index: score = shared words."""

    passages: Sequence[Passage]

    def search(self, question: str, k: int = 3) -> list[Passage]:
        words = set(question.lower().split())
        scored = [(len(words & set(p.text.lower().split())), p.doc_id, p) for p in self.passages]
        return [p for score, _, p in sorted(scored, key=lambda s: (-s[0], s[1])) if score > 0][:k]


def estimate_tokens(text: str) -> int:
    return len(text) // 4 + 1  # about four characters per token for English text


@dataclass
class DraftingAssistant:
    endpoints: Sequence[Endpoint]  # in order of preference
    models: Mapping[str, LanguageModel]  # endpoint name -> client
    rules: Constraints
    budget: BudgetGuard
    index: KeywordIndex
    healthy: set[str]
    log: list[str] = field(default_factory=list)

    def draft(self, email: str) -> Draft:
        self.log.append(f"received: {redact(email)}")
        passages = self.index.search(email)
        if not passages:
            return self._hand_off("no policy passage matches")
        try:
            endpoint = choose_endpoint(self.endpoints, self.rules, self.healthy)
        except NoCompliantEndpoint as error:
            return self._hand_off(str(error))
        prompt = build_prompt(email, passages)
        tokens = estimate_tokens(prompt) + MAX_OUTPUT_TOKENS
        if not self.budget.try_spend(Decimal(tokens) / 1000 * endpoint.eur_per_1k_tokens):
            return self._hand_off("monthly budget reached")
        text = self.models[endpoint.name].complete(prompt, MAX_OUTPUT_TOKENS)
        self.log.append(f"drafted on {endpoint.name}: {redact(text)}")
        return Draft("drafted", text, tuple(p.doc_id for p in passages), endpoint.name)

    def _hand_off(self, reason: str) -> Draft:
        self.log.append(f"queued for a claims handler: {reason}")
        return Draft("queued_for_human", "")


def build_prompt(email: str, passages: Sequence[Passage]) -> str:
    sources = "\n".join(f"[{p.doc_id}] {p.text}" for p in passages)
    return (
        "Draft a reply for a claims handler to review. Use only the sources and cite them as [doc_id].\n"
        f"Sources:\n{sources}\n\n<customer_email>\n{email}\n</customer_email>"
    )
