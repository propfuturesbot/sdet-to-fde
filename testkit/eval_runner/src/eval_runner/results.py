"""A results file per run (JSON), and the diff between two runs: which cases got better, which got worse.

Comparing per case, not just the totals, matters: a new prompt can keep 90% accuracy while fixing five cases
and breaking five others, and those ten cases are what a reviewer needs to see.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from eval_runner.runner import CaseResult, RunResult


def save_run(run: RunResult, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "name": run.name,
        "scorers": run.scorers,
        "repeats": run.repeats,
        "summary": run.summary(),
        "cases": [asdict(c) for c in run.cases],
    }
    path.write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def load_run(path: Path) -> RunResult:
    body = json.loads(path.read_text(encoding="utf-8"))
    cases = [CaseResult(**c) for c in body["cases"]]
    return RunResult(name=body["name"], scorers=body["scorers"], repeats=body["repeats"], cases=cases)


@dataclass(frozen=True)
class Change:
    id: str
    before: float
    after: float
    outputs_before: list[str]
    outputs_after: list[str]


@dataclass(frozen=True)
class RunDiff:
    scorer: str
    better: list[Change]
    worse: list[Change]
    unchanged: int
    only_before: list[str]  # case ids in the old run only (removed from the golden set?)
    only_after: list[str]
    summary_before: dict[str, object]
    summary_after: dict[str, object]


def diff_runs(before: RunResult, after: RunResult) -> RunDiff:
    """Match cases by id (a dict per run: O(n) overall) and compare the primary score of the newer run."""
    scorer = after.scorers[0]
    old = {c.id: c for c in before.cases}
    new = {c.id: c for c in after.cases}
    better: list[Change] = []
    worse: list[Change] = []
    for case_id in sorted(old.keys() & new.keys()):
        a, b = old[case_id], new[case_id]
        change = Change(case_id, a.scores.get(scorer, 0.0), b.scores[scorer], a.outputs, b.outputs)
        if change.after > change.before:
            better.append(change)
        elif change.after < change.before:
            worse.append(change)
    return RunDiff(
        scorer=scorer,
        better=better,
        worse=worse,
        unchanged=len(old.keys() & new.keys()) - len(better) - len(worse),
        only_before=sorted(old.keys() - new.keys()),
        only_after=sorted(new.keys() - old.keys()),
        summary_before=before.summary(),
        summary_after=after.summary(),
    )
