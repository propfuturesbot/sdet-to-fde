"""A canary release: the new version serves a small slice of customers first, and is compared with the rest.

**The split is by customer, by a stable hash.** `sha256(customer) % 100 < percent` puts a customer on the
same side on every request and every server, so nobody flips between two versions mid-conversation, and
raising the percentage only adds customers. Python's built-in `hash()` would not do: it is salted per process,
so two servers would disagree.

**The verdict compares the two arms over the same period**, so traffic and time of day affect both alike.
It waits until the canary has enough requests to mean something, then rolls back on any of: a higher error
rate, a slower p95, more thumbs down. Otherwise it promotes.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Literal


def in_canary(customer: str, percent: int) -> bool:
    bucket = int.from_bytes(hashlib.sha256(customer.encode()).digest()[:8], "big") % 100
    return bucket < percent


@dataclass
class Arm:
    requests: int = 0
    errors: int = 0
    thumbs_down: int = 0
    ratings: int = 0
    latencies_ms: list[float] = field(default_factory=list)

    def observe(self, latency_ms: float, error: bool = False) -> None:
        self.requests += 1
        self.errors += error
        if not error:
            self.latencies_ms.append(latency_ms)

    def rate(self, thumbs_up: bool) -> None:
        self.ratings += 1
        self.thumbs_down += not thumbs_up

    @property
    def error_rate(self) -> float:
        return self.errors / self.requests if self.requests else 0.0

    @property
    def down_rate(self) -> float:
        return self.thumbs_down / self.ratings if self.ratings else 0.0

    @property
    def p95_ms(self) -> float:
        ordered = sorted(self.latencies_ms)
        return ordered[max(1, round(0.95 * len(ordered))) - 1] if ordered else 0.0


@dataclass(frozen=True)
class CanaryPolicy:
    min_requests: int = 200
    max_error_increase: float = 0.01  # absolute: 1% -> 2% is too much
    max_p95_ratio: float = 1.25
    max_down_increase: float = 0.05
    min_ratings: int = 30  # thumbs are rare; below this the rate is not compared


@dataclass(frozen=True)
class Verdict:
    decision: Literal["promote", "rollback", "wait"]
    reasons: list[str]


def judge(baseline: Arm, canary: Arm, policy: CanaryPolicy = CanaryPolicy()) -> Verdict:
    if canary.requests < policy.min_requests:
        return Verdict("wait", [f"{canary.requests} of {policy.min_requests} canary requests so far"])
    reasons = []
    if canary.error_rate - baseline.error_rate > policy.max_error_increase:
        reasons.append(f"error rate {baseline.error_rate:.1%} -> {canary.error_rate:.1%}")
    if baseline.p95_ms and canary.p95_ms > baseline.p95_ms * policy.max_p95_ratio:
        reasons.append(f"p95 latency {baseline.p95_ms:.0f} ms -> {canary.p95_ms:.0f} ms")
    enough_ratings = min(baseline.ratings, canary.ratings) >= policy.min_ratings
    if enough_ratings and canary.down_rate - baseline.down_rate > policy.max_down_increase:
        reasons.append(f"thumbs down {baseline.down_rate:.1%} -> {canary.down_rate:.1%}")
    return (
        Verdict("rollback", reasons) if reasons else Verdict("promote", ["no worse on errors, p95, thumbs"])
    )
