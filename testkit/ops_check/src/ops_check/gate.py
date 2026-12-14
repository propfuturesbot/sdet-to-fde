"""The eval gate: block a deploy when a candidate's quality drops against a pinned baseline.

Both runs are eval_runner results files on the same golden set. The gate checks, per policy:
- the mean primary score may drop by at most `max_accuracy_drop`;
- at most `max_regressions` cases may go from right to wrong. The mean alone hides regressions: a change can
  fix one case and break three and still sit inside a "noise" tolerance. At temperature 0 a case that flips
  is usually a real change (project 5 measured 99% agreement between repeated runs), so count them;
- the candidate must answer every baseline case. Dropping the hard cases from the set must never pass.

The baseline is pinned (a file in the repo, changed by a reviewed commit), never "the last run": a ratchet
that compares each night to the night before lets quality slide one point at a time.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from eval_runner import RunResult, diff_runs


@dataclass(frozen=True)
class GatePolicy:
    max_accuracy_drop: float = 0.02
    max_regressions: int | None = 1  # None: the mean alone decides
    min_score: float | None = None  # an absolute floor, whatever the baseline


@dataclass(frozen=True)
class GateResult:
    passed: bool
    scorer: str
    baseline_score: float
    candidate_score: float
    regressions: list[str] = field(default_factory=list)
    fixes: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)

    def summary(self) -> str:
        verdict = "PASS" if self.passed else "BLOCK"
        head = (
            f"{verdict}: {self.scorer} {self.baseline_score:.1%} -> {self.candidate_score:.1%}, "
            f"{len(self.regressions)} regressed, {len(self.fixes)} fixed"
        )
        return "\n".join([head, *(f"  - {r}" for r in self.reasons)])


def gate(baseline: RunResult, candidate: RunResult, policy: GatePolicy) -> GateResult:
    diff = diff_runs(baseline, candidate)
    scorer = diff.scorer
    before = float(baseline.summary()[f"mean_{scorer}"])
    after = float(candidate.summary()[f"mean_{scorer}"])
    regressions = [c.id for c in diff.worse]
    reasons: list[str] = []
    if before - after > policy.max_accuracy_drop + 1e-9:
        reasons.append(f"mean {scorer} dropped {before - after:.1%} (allowed {policy.max_accuracy_drop:.1%})")
    if policy.max_regressions is not None and len(regressions) > policy.max_regressions:
        reasons.append(
            f"{len(regressions)} cases regressed (allowed {policy.max_regressions}): {', '.join(regressions)}"
        )
    if policy.min_score is not None and after < policy.min_score:
        reasons.append(f"mean {scorer} {after:.1%} is under the floor {policy.min_score:.1%}")
    if diff.only_before:
        reasons.append(f"cases missing from the candidate run: {', '.join(diff.only_before)}")
    return GateResult(
        passed=not reasons,
        scorer=scorer,
        baseline_score=before,
        candidate_score=after,
        regressions=regressions,
        fixes=[c.id for c in diff.better],
        reasons=reasons,
    )
