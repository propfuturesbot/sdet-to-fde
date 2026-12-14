"""From an eval run (the eval runner's results JSON) to the numbers a non-technical reader needs.

Every case lands in one of three buckets: right, wrong, or no answer (the task raised or timed out on every
run). A case the system never answered says nothing about the answers it gives, so it is left out of the
score: a timeout is an infrastructure problem, not a wrong tag. The chart and the sentence are both drawn
from one `Outcome`, so they can never disagree.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from eval_runner import CaseResult, RunResult, load_run

ERROR_PREFIX = "error:"  # how the eval runner records a run of a case that raised


@dataclass(frozen=True)
class Outcome:
    label: str  # what a reader calls this setup, e.g. "Routed (recommended)"
    right: int
    wrong: int
    no_answer: int
    misses: tuple[CaseResult, ...]  # the wrong and unanswered cases, for the report's table

    @property
    def total(self) -> int:
        return self.right + self.wrong + self.no_answer

    @property
    def rate(self) -> float:
        return self.right / self.total if self.total else 0.0


def unanswered(case: CaseResult) -> bool:
    return all(out.startswith(ERROR_PREFIX) for out in case.outputs)


def outcome(run: RunResult, label: str, pass_mark: float = 1.0) -> Outcome:
    """Sort every case into right, wrong or no answer, in O(n). Right means the primary score reaches
    `pass_mark`; with repeated runs the score is the mean, so 1.0 means right every time."""
    primary = run.scorers[0]
    cases = [c for c in run.cases if not unanswered(c)]  # no answer: nothing to score
    misses = tuple(c for c in cases if unanswered(c) or c.scores[primary] < pass_mark)
    no_answer = sum(1 for c in misses if unanswered(c))
    return Outcome(label, len(cases) - len(misses), len(misses) - no_answer, no_answer, misses)


def load_outcome(path: Path, label: str) -> Outcome:
    return outcome(load_run(path), label)


def percent(value: float) -> str:
    return f"{value * 100:.1f}%"


def sentence(focus: Outcome, unit: str = "test tickets") -> str:
    """The one sentence under the chart, in words a sponsor uses: counts first, then the percentage."""
    said = f"{focus.label}: {focus.right} of {focus.total} {unit} right ({percent(focus.rate)})"
    rest = [f"{n} {what}" for n, what in ((focus.wrong, "wrong"), (focus.no_answer, "with no answer")) if n]
    return said + (f", {' and '.join(rest)}." if rest else ".")


def noise_points(total: int) -> float:
    """How many percentage points one case is worth: on a small golden set a change of a case or two is
    noise, and the report says so before anyone celebrates a two-point gain."""
    return 100 / total if total else 0.0
