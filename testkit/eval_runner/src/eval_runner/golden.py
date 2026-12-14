"""The golden set: labelled cases in JSONL, one per line: {"id", "input": {...}, "expected", "tags": [...]}.

Loading is strict (unknown keys, a missing field or a repeated id stop the load with the line number): a
golden set nobody can trust is worse than none.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    input: dict[str, Any]
    expected: str
    tags: tuple[str, ...] = ()


def load_golden(path: Path) -> list[Case]:
    cases: list[Case] = []
    seen: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            case = Case.model_validate(json.loads(line))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ValueError(f"{path.name}:{number}: not a valid case: {exc}") from exc
        if case.id in seen:
            raise ValueError(f"{path.name}:{number}: duplicate case id {case.id!r}")
        seen.add(case.id)
        cases.append(case)
    return cases
