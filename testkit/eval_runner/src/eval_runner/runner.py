"""Run a task over every golden case, `repeats` times each, and score every answer.

Running a case more than once shows how stable the answers are: the agreement rate is the share of runs that
gave the most common answer (1.0 = always the same answer). A case that flips between runs cannot be trusted
even when its average score looks fine.
"""

from __future__ import annotations

import statistics
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from eval_runner.cost import call_cost
from eval_runner.golden import Case
from eval_runner.scorers import Scorer


class CallStats(Protocol):
    """What the runner needs from one model call (llmkit's ChatResult has exactly these)."""

    @property
    def model(self) -> str: ...
    @property
    def input_tokens(self) -> int: ...
    @property
    def output_tokens(self) -> int: ...
    @property
    def latency_ms(self) -> float: ...


@dataclass(frozen=True)
class TaskOutput:
    output: str
    calls: Sequence[CallStats] = ()


Task = Callable[[dict[str, Any]], TaskOutput]


@dataclass(frozen=True)
class CaseResult:
    id: str
    expected: str
    outputs: list[str]  # one per run; "error: ..." when the task raised
    scores: dict[str, float]  # scorer name -> mean over the runs
    agreement: float
    cost_usd: float  # all runs together
    input_tokens: int  # all runs together
    output_tokens: int
    latency_ms: float  # mean per run
    models: dict[str, int] = field(default_factory=dict)  # model -> calls, over all runs
    tags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class RunResult:
    name: str
    scorers: list[str]  # the first one is the primary score (pass/fail, diffs, per-tag breakdown)
    repeats: int
    cases: list[CaseResult]

    def summary(self) -> dict[str, Any]:
        latencies = sorted(c.latency_ms for c in self.cases)
        return {
            "cases": len(self.cases),
            "repeats": self.repeats,
            **{f"mean_{s}": _mean(c.scores[s] for c in self.cases) for s in self.scorers},
            "mean_agreement": _mean(c.agreement for c in self.cases),
            "cost_usd": round(sum(c.cost_usd for c in self.cases), 6),
            "input_tokens": sum(c.input_tokens for c in self.cases),
            "output_tokens": sum(c.output_tokens for c in self.cases),
            "latency_ms_p50": round(_percentile(latencies, 50), 1),
            "latency_ms_p95": round(_percentile(latencies, 95), 1),
            "models": dict(sum((Counter(c.models) for c in self.cases), Counter())),
        }

    def by_tag(self) -> dict[str, float]:
        """Mean primary score per tag, e.g. per language: where a total hides a whole group failing."""
        groups: dict[str, list[float]] = {}
        for case in self.cases:
            for tag in case.tags:
                groups.setdefault(tag, []).append(case.scores[self.scorers[0]])
        return {tag: _mean(scores) for tag, scores in sorted(groups.items())}


def _mean(values: Any) -> float:
    values = list(values)
    return round(statistics.fmean(values), 4) if values else 0.0


def _percentile(sorted_values: list[float], pct: int) -> float:
    """Nearest-rank percentile on an already sorted list: O(1) after the O(n log n) sort."""
    if not sorted_values:
        return 0.0
    rank = max(1, round(pct / 100 * len(sorted_values)))
    return sorted_values[rank - 1]


def run_case(case: Case, task: Task, scorers: Sequence[Scorer], repeats: int) -> CaseResult:
    outputs: list[str] = []
    calls: list[CallStats] = []
    for _ in range(repeats):
        try:
            answer = task(case.input)
        except Exception as exc:  # one broken case is a failed case, not a crashed eval
            outputs.append(f"error: {type(exc).__name__}")
            continue
        outputs.append(answer.output)
        calls.extend(answer.calls)
    most_common = Counter(outputs).most_common(1)[0][1]
    return CaseResult(
        id=case.id,
        expected=case.expected,
        outputs=outputs,
        scores={s.name: _mean(s.score(case.expected, out) for out in outputs) for s in scorers},
        agreement=round(most_common / repeats, 4),
        cost_usd=sum(call_cost(c.model, c.input_tokens, c.output_tokens) for c in calls),
        input_tokens=sum(c.input_tokens for c in calls),
        output_tokens=sum(c.output_tokens for c in calls),
        latency_ms=round(sum(c.latency_ms for c in calls) / repeats, 1),
        models=dict(Counter(c.model for c in calls)),
        tags=list(case.tags),
    )


def run_eval(
    cases: Sequence[Case], task: Task, scorers: Sequence[Scorer], *, repeats: int = 1, name: str = "run"
) -> RunResult:
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    if not scorers:
        raise ValueError("at least one scorer is needed")
    results = [run_case(case, task, scorers, repeats) for case in cases]
    return RunResult(name=name, scorers=[s.name for s in scorers], repeats=repeats, cases=results)
