"""The regression set: every failure found so far is a case in data/regression.jsonl, replayed here.

A case with `bug` was caused by a planted bug: it catches it on the starter. A case with `known_in` still
fails in those trees (an open problem the go/no-go names); it is a strict xfail there, so the day it starts
passing the build says so and the case is promoted.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

import pytest
from rag_eval import RegressionSet, run_cases

DATA = Path(__file__).resolve().parents[1] / "data"
REGRESSION = RegressionSet(DATA / "regression.jsonl")


def meets(expect: dict[str, Any], text: str, refused: bool) -> bool:
    return (
        refused == expect.get("refused", refused)
        and text.startswith(expect.get("starts_with", ""))
        and all(s in text for s in expect.get("contains", []))
        and not any(s in text for s in expect.get("absent", []))
    )


def params() -> list[Any]:
    out = []
    for case in REGRESSION.load():
        marks = [pytest.mark.catches(case["bug"])] if "bug" in case else []
        if os.environ.get("SDET_TREE", "solution") in case.get("known_in", []):
            marks.append(pytest.mark.xfail(strict=True, reason=f"known failure: {case['found']}"))
        out.append(pytest.param(case, id=case["id"], marks=marks))
    return out


@pytest.mark.parametrize("case", params())
def test_p06_regression_case(assistant, case: dict[str, Any]) -> None:
    answer = assistant.ask(case["question"], case["role"])
    assert meets(case["expect"], answer.text, answer.refused), answer.text


def test_p06_known_failures_run_first_and_new_ones_are_recorded(tmp_path: Path) -> None:
    """The eval runner over the recorded release candidate: regression cases first, new failures appended."""
    regression = RegressionSet(tmp_path / "regression.jsonl")
    shutil.copy(REGRESSION.path, regression.path)
    answers = {a["id"]: a for a in json.loads((DATA / "answers-solution.json").read_text(encoding="utf-8"))}
    cases = [{"id": qid, "expect": {"refused": False}} for qid in ("q01", "q25")] + REGRESSION.load()
    cases.append({"id": "q43", "expect": {"refused": False}})  # a new failure: the solution refuses it
    result = run_cases(
        cases,
        lambda c: meets(c["expect"], answers[c["id"]]["answer"], answers[c["id"]]["refused"]),
        regression,
    )
    known = [c["id"] for c in REGRESSION.load()]
    assert list(result.order[: len(known)]) == known
    assert set(result.failed) == {"q41", "q29", "q43"}
    assert result.added_to_regression == 1
    assert regression.load()[-1]["id"] == "q43"
