from __future__ import annotations

from pathlib import Path

from rag_eval import RegressionSet, run_cases

CASES = [{"id": "q1", "ok": True}, {"id": "q2", "ok": False}, {"id": "q3", "ok": True}]


def test_rag_eval_failures_are_added_once(tmp_path: Path) -> None:
    regression = RegressionSet(tmp_path / "regression.jsonl")
    first = run_cases(CASES, lambda case: case["ok"], regression)
    second = run_cases(CASES, lambda case: case["ok"], regression)
    assert (first.failed, first.added_to_regression) == (("q2",), 1)
    assert second.added_to_regression == 0
    assert [case["id"] for case in regression.load()] == ["q2"]


def test_rag_eval_known_failures_run_first(tmp_path: Path) -> None:
    regression = RegressionSet(tmp_path / "regression.jsonl")
    regression.add([{"id": "q3"}])
    assert run_cases(CASES, lambda case: True, regression).order == ("q3", "q1", "q2")


def test_rag_eval_a_missing_file_is_an_empty_set(tmp_path: Path) -> None:
    assert RegressionSet(tmp_path / "none.jsonl").load() == []
