"""Alert rules over sliding windows: cost, latency, error rate and eval score.

A rule names a metric, a statistic over the last `window_s` seconds, a comparison and a threshold, e.g.
"p95 of latency_ms over 5 minutes > 8000". Each (metric, window) pair keeps one `SlidingWindow`, shared by
every rule that asks for it, so an event costs one insert per window, not one per rule.

`min_samples` stops a rule from firing on two requests at 3 a.m.: an error rate of 50% from one failure in
two calls is noise; from 20 failures in 40 it is an incident.
"""

from __future__ import annotations

import operator
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Literal

from ops_check.window import SlidingWindow

Stat = Literal["count", "sum", "mean", "p50", "p95", "p99"]
Op = Literal[">", "<"]
Severity = Literal["page", "ticket"]
_OPS: dict[Op, Callable[[float, float], bool]] = {">": operator.gt, "<": operator.lt}


@dataclass(frozen=True)
class AlertRule:
    name: str
    metric: str
    stat: Stat
    op: Op
    threshold: float
    window_s: float
    min_samples: int = 1
    severity: Severity = "page"

    def describe(self) -> str:
        return f"{self.stat}({self.metric}) over {self.window_s / 60:g} min {self.op} {self.threshold:g}"


@dataclass(frozen=True)
class Alert:
    rule: str
    severity: Severity
    value: float
    at: float
    message: str


def _stat(window: SlidingWindow, stat: Stat) -> float:
    match stat:
        case "count":
            return float(window.count)
        case "sum":
            return window.sum
        case "mean":
            return window.mean
        case _:
            return window.percentile(float(stat[1:]))


class AlertEvaluator:
    """Feed it events with `observe`, ask `evaluate(now)` which rules are firing."""

    def __init__(self, rules: Iterable[AlertRule]) -> None:
        self.rules = list(rules)
        self._windows: dict[tuple[str, float], SlidingWindow] = {
            (r.metric, r.window_s): SlidingWindow(r.window_s) for r in self.rules
        }
        self._by_metric: dict[str, list[SlidingWindow]] = {}
        for (metric, _), window in self._windows.items():
            self._by_metric.setdefault(metric, []).append(window)

    def observe(self, metric: str, t: float, value: float) -> None:
        """A metric no rule watches is ignored: O(1) to find its windows, one insert per window."""
        for window in self._by_metric.get(metric, []):
            window.add(t, value)

    def evaluate(self, now: float) -> list[Alert]:
        alerts: list[Alert] = []
        for rule in self.rules:
            window = self._windows[(rule.metric, rule.window_s)]
            window.expire(now)
            if window.count < rule.min_samples:
                continue
            value = _stat(window, rule.stat)
            if _OPS[rule.op](value, rule.threshold):
                message = f"{rule.name}: {rule.describe()} (now {value:.4g}, {window.count} samples)"
                alerts.append(Alert(rule.name, rule.severity, value, now, message))
        return alerts


# Starting points for an LLM service. Tune the thresholds on your own traffic: an alert nobody acts on is
# noise that trains people to ignore the pager.
DEFAULT_RULES: tuple[AlertRule, ...] = (
    AlertRule("spend-spike", "cost_usd", "sum", ">", 5.0, window_s=3600, severity="page"),
    AlertRule("slow-answers", "latency_ms", "p95", ">", 8000, window_s=300, min_samples=20),
    AlertRule("errors", "error", "mean", ">", 0.05, window_s=300, min_samples=20),
    AlertRule("quality-drop", "eval_score", "mean", "<", 0.93, window_s=86400, severity="ticket"),
    AlertRule(
        "thumbs-down", "thumbs_down", "mean", ">", 0.25, window_s=3600, min_samples=30, severity="ticket"
    ),
)
