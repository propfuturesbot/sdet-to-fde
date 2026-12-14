"""A regression set built from failures: every case that ever failed is kept, and run first next time.

Failures are the most valuable test cases there are: each one is a real way the system went wrong. Appending
them to a JSONL file (one case per line, keyed by id, never duplicated) and running them before the rest
means a fix that regresses shows up in the first seconds of a run, not at the end.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

Case = Mapping[str, Any]


class RegressionSet:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line]

    def ids(self) -> set[str]:
        return {case["id"] for case in self.load()}

    def add(self, cases: Iterable[Case]) -> int:
        """Append cases not already in the set; returns how many were new."""
        known = self.ids()
        new = [case for case in cases if case["id"] not in known]
        if new:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.writelines(json.dumps(dict(case), ensure_ascii=False) + "\n" for case in new)
        return len(new)


@dataclass(frozen=True)
class RunResult:
    order: tuple[str, ...]
    failed: tuple[str, ...]
    added_to_regression: int


def run_cases(cases: Sequence[Case], passes: Callable[[Case], bool], regression: RegressionSet) -> RunResult:
    """Run the known failures first, then everything else; record any new failure in the regression set."""
    known = regression.ids()
    ordered = sorted(cases, key=lambda case: case["id"] not in known)  # stable: False (known) sorts first
    failed = [case for case in ordered if not passes(case)]
    added = regression.add(failed)
    return RunResult(tuple(c["id"] for c in ordered), tuple(c["id"] for c in failed), added)
