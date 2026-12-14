"""The eval runner with fake tasks: golden set, scorers, repeats and variance, cost, results and diffs."""

from __future__ import annotations

import json
from dataclasses import dataclass
from itertools import cycle
from pathlib import Path
from typing import Any

import pytest
from eval_runner import (
    Case,
    ExactMatch,
    FuzzyMatch,
    LabelInSet,
    NormalisedMatch,
    TaskOutput,
    call_cost,
    diff_runs,
    load_golden,
    load_run,
    run_eval,
    save_run,
)


@dataclass(frozen=True)
class Call:
    model: str = "fake"
    input_tokens: int = 1000
    output_tokens: int = 100
    latency_ms: float = 20.0


EN, ES = "charged twice", "no puedo entrar"
CASES = [
    Case(id="a", input={"text": EN}, expected="billing", tags=("en",)),
    Case(id="b", input={"text": ES}, expected="login", tags=("es",)),
]


def answers(mapping: dict[str, list[str]], model: str = "fake"):  # type: ignore[no-untyped-def]
    """A task that answers each input with the next of its scripted answers (to simulate a flaky model)."""
    streams = {text: cycle(outs) for text, outs in mapping.items()}

    def task(case_input: dict[str, Any]) -> TaskOutput:
        return TaskOutput(next(streams[case_input["text"]]), [Call(model=model)])

    return task


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> Path:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def test_load_golden(tmp_path: Path) -> None:
    path = write_jsonl(
        tmp_path / "g.jsonl", [{"id": "a", "input": {"x": 1}, "expected": "y", "tags": ["en"]}]
    )
    assert load_golden(path) == [Case(id="a", input={"x": 1}, expected="y", tags=("en",))]


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([{"id": "a", "input": {}, "expected": "y"}, {"id": "a", "input": {}, "expected": "z"}], "duplicate"),
        ([{"id": "a", "input": {}}], "g.jsonl:1"),
        ([{"id": "a", "input": {}, "expected": "y", "lable": "typo"}], "not a valid case"),
    ],
)
def test_load_golden_rejects_bad_files(tmp_path: Path, rows: list[dict[str, Any]], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        load_golden(write_jsonl(tmp_path / "g.jsonl", rows))


def test_scorers() -> None:
    assert ExactMatch().score("billing", "billing") == 1.0
    assert ExactMatch().score("billing", "Billing.") == 0.0
    assert NormalisedMatch().score("billing", "  Billing. ") == 1.0
    assert NormalisedMatch().score("Facturación", "facturacion") == 1.0
    assert FuzzyMatch().score("double charge", "double charged") > 0.9
    assert FuzzyMatch().score("billing", "login") == 0.5  # half "right": why fuzzy is wrong for labels
    in_set = LabelInSet(["billing", "login"])
    assert (in_set.score("login", "billing"), in_set.score("login", "other")) == (1.0, 0.0)


def test_repeats_measure_agreement_and_average_the_score() -> None:
    task = answers({EN: ["billing", "billing", "refund", "billing"], ES: ["login"]})
    run = run_eval(CASES, task, [ExactMatch()], repeats=4)
    a, b = run.cases
    assert (a.outputs, a.agreement, a.scores["exact"]) == (
        ["billing", "billing", "refund", "billing"],
        0.75,
        0.75,
    )
    assert (b.agreement, b.scores["exact"]) == (1.0, 1.0)
    assert run.summary()["mean_agreement"] == 0.875


def test_cost_and_latency_per_call() -> None:
    assert call_cost("qwen3:4b", 10_000, 1_000) == 0.0
    assert call_cost("hosted-small", 1_000_000, 1_000_000) == pytest.approx(0.75)
    with pytest.raises(KeyError, match="add it"):
        call_cost("mystery-model", 1, 1)
    run = run_eval(
        CASES,
        answers({EN: ["billing"], ES: ["login"]}, "hosted-small"),
        [ExactMatch()],
        repeats=2,
    )
    case = run.cases[0]
    assert case.cost_usd == pytest.approx(2 * (1000 * 0.15 + 100 * 0.60) / 1_000_000)
    assert (case.latency_ms, case.models) == (20.0, {"hosted-small": 2})
    assert (case.input_tokens, case.output_tokens) == (2000, 200)


def test_a_task_that_raises_is_a_failed_case_not_a_crash() -> None:
    def task(case_input: dict[str, Any]) -> TaskOutput:
        raise ValueError("model said nonsense")

    run = run_eval(CASES[:1], task, [ExactMatch()])
    assert run.cases[0].outputs == ["error: ValueError"] and run.cases[0].scores["exact"] == 0.0


def test_by_tag_shows_a_group_that_fails() -> None:
    run = run_eval(CASES, answers({EN: ["billing"], ES: ["other"]}), [ExactMatch()])
    assert run.by_tag() == {"en": 1.0, "es": 0.0}


def test_results_round_trip_and_diff(tmp_path: Path) -> None:
    v1 = run_eval(
        CASES,
        answers({EN: ["billing"], ES: ["other"]}),
        [ExactMatch()],
        name="v1",
    )
    v2 = run_eval(CASES, answers({EN: ["refund"], ES: ["login"]}), [ExactMatch()], name="v2")
    save_run(v1, tmp_path / "v1.json")
    save_run(v2, tmp_path / "v2.json")
    assert load_run(tmp_path / "v1.json") == v1
    diff = diff_runs(load_run(tmp_path / "v1.json"), load_run(tmp_path / "v2.json"))
    assert [c.id for c in diff.better] == ["b"] and [c.id for c in diff.worse] == ["a"]
    assert (diff.better[0].outputs_before, diff.better[0].outputs_after) == (["other"], ["login"])
    assert diff.unchanged == 0 and diff.only_before == diff.only_after == []
