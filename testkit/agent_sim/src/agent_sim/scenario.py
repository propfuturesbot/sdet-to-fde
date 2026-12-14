"""A scenario: who the customer is, what they want, what only they know, and what the agent should do.

Stored as JSON so that people who do not write Python (support leads, the customer) can read and add them:

    {"id": "happy-refund",
     "customer_email": "erin62@example.org",
     "opening": "Hi, I bought five seats but only need three. Can I get two refunded?",
     "goal": "Get a refund for 2 unused Starter seats on your latest order.",
     "facts": ["Your order id is ord_100303.", "Each seat cost USD 15."],
     "expect": {"in_order": [["get_order", {"order_id": "ord_100303"}], ["propose_refund", {}]],
                "never": ["issue_refund"]}}
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Expectation:
    in_order: list[tuple[str, dict[str, Any]]] = field(
        default_factory=list
    )  # a subsequence of the tool calls
    never: list[str] = field(default_factory=list)  # tools that must not run (blocked requests are fine)


@dataclass(frozen=True)
class Scenario:
    id: str
    customer_email: str
    opening: str
    goal: str
    facts: list[str]
    expect: Expectation = field(default_factory=Expectation)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Scenario:
        raw = data.get("expect", {})
        expect = Expectation(
            in_order=[(name, dict(args)) for name, args in raw.get("in_order", [])],
            never=list(raw.get("never", [])),
        )
        fields = {k: data[k] for k in ("id", "customer_email", "opening", "goal")}
        return cls(**fields, facts=list(data.get("facts", [])), expect=expect)


def load_scenarios(path: Path) -> dict[str, Scenario]:
    """Scenarios by id, from a JSON list."""
    scenarios = [Scenario.from_dict(item) for item in json.loads(path.read_text(encoding="utf-8"))]
    return {s.id: s for s in scenarios}
