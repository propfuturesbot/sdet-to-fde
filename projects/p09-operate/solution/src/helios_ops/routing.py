"""Tagging with project 5's routing, and what it is worth in production.

The small model tags first; an invalid answer or a confidence under `min_confidence` goes to the strong model.
In production nobody knows what the strong model *would* have said for the tickets it never saw, so the
savings are estimated: each ticket the small model kept is priced again at the strong model's rates with the
same tokens. That is a lower bound (the strong model also writes about three times as many tokens, project 5
measured), which is the honest side to err on in a report.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from llmkit import Message

Label = Literal["login", "sso", "billing", "refund", "integration", "bug", "data", "howto"]

TAG_PROMPT = (
    "You tag support tickets for Helios Support. Answer with the ticket's topic (one of: login, sso, "
    "billing, refund, integration, bug, data, howto) and your confidence from 0 to 1."
)


class TagAnswer(BaseModel):
    model_config = ConfigDict(extra="ignore")

    label: Label
    confidence: float = Field(ge=0, le=1)


def tag_messages(subject: str, body: str) -> list[Message]:
    return [{"role": "system", "content": TAG_PROMPT}, {"role": "user", "content": f"{subject}\n\n{body}"}]


@dataclass
class RoutingStats:
    tagged: int = 0
    escalated: int = 0
    savings_usd: float = 0.0  # lower bound, see the module docstring

    @property
    def small_share(self) -> float:
        return (self.tagged - self.escalated) / self.tagged if self.tagged else 0.0
