"""The 2 a.m. drill: replay realistic failures through the alert rules; which one fires first, and when?

Each scenario is eight hours of seeded traffic (a request every 6 s: 1.5-2.5 s latency, $0.004 a call,
0.5% errors, one in ten drafts rated, 5% of ratings down, an eval run every 6 hours) with a fault starting
after one hour. The question for each: what would the person on call see first, and how long after it started?

The answers worth arguing about are the ones where nothing fires:
- a cache that serves one customer's answer to another changes no metric at all. Only a test can catch it
  (tests/test_p09_cache.py proves the key includes the customer);
- a prompt change that doubles output tokens doubles spend, but stays under an absolute $5/hour threshold.
  A relative rule ("spend up 50% on the same hour last week") would catch it.
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from dataclasses import dataclass

from ops_check import DEFAULT_RULES, AlertEvaluator, AlertRule

HOUR = 3600.0
FAULT_AT = HOUR
HORIZON = 8 * HOUR

SCENARIOS = {
    "model-endpoint-down": "the model server stops answering (every call errors)",
    "gpu-contention": "a batch job shares the GPU (latency x5)",
    "retry-loop": "a client retries in a loop (ten extra calls per request)",
    "bad-release": "a release makes drafts worse (thumbs down 5% -> 35%, eval 96.5% -> 89%)",
    "token-bloat": "a prompt change doubles output tokens (cost x2)",
    "cache-leak": "the cache serves one customer's draft to another",
}


@dataclass(frozen=True)
class DrillResult:
    scenario: str
    first_rule: str | None
    minutes_to_alert: float | None


def _events(scenario: str, rng: random.Random) -> Iterator[tuple[float, str, float]]:
    t = 0.0
    while t < HORIZON:
        broken = t >= FAULT_AT
        latency = rng.uniform(1500, 2500) * (5 if broken and scenario == "gpu-contention" else 1)
        error = (broken and scenario == "model-endpoint-down") or rng.random() < 0.005
        cost = 0.004 * (2 if broken and scenario == "token-bloat" else 1)
        calls = 11 if broken and scenario == "retry-loop" else 1
        for _ in range(calls):
            yield t, "error", float(error)
            yield t, "cost_usd", 0.0 if error else cost
            if not error:
                yield t, "latency_ms", latency
        if rng.random() < 0.1:
            down = 0.35 if broken and scenario == "bad-release" else 0.05
            yield t, "thumbs_down", float(rng.random() < down)
        if t % (6 * HOUR) == 0:
            yield t, "eval_score", 0.89 if broken and scenario == "bad-release" else 0.965
        t += 6.0


def run_drill(scenario: str, rules: tuple[AlertRule, ...] = DEFAULT_RULES, seed: int = 2) -> DrillResult:
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario {scenario!r}; choose from {sorted(SCENARIOS)}")
    evaluator = AlertEvaluator(rules)
    next_check = 0.0
    for t, metric, value in _events(scenario, random.Random(seed)):
        evaluator.observe(metric, t, value)
        if t >= next_check:  # the alerting system evaluates once a minute
            next_check = t + 60
            fired = [a for a in evaluator.evaluate(t) if t >= FAULT_AT]
            if fired:
                return DrillResult(scenario, fired[0].rule, round((t - FAULT_AT) / 60, 1))
    return DrillResult(scenario, None, None)


def run_all() -> list[DrillResult]:
    return [run_drill(name) for name in SCENARIOS]
