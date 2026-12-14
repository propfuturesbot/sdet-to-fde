"""The eval gate on two eval_runner runs: the mean, per-case regressions, a floor and missing cases."""

from __future__ import annotations

from pathlib import Path

from eval_runner import CaseResult, RunResult, save_run
from ops_check import GatePolicy, gate
from ops_check.cli import app
from typer.testing import CliRunner


def run(name: str, right: list[bool], ids: list[str] | None = None) -> RunResult:
    ids = ids or [f"c{i}" for i in range(len(right))]
    cases = [
        CaseResult(i, "x", ["x" if ok else "y"], {"exact": float(ok)}, 1.0, 0.0, 0, 0, 0.0)
        for i, ok in zip(ids, right, strict=True)
    ]
    return RunResult(name, ["exact"], 1, cases)


BASE = run("base", [True] * 18 + [False, False])  # 90%


def test_the_mean_alone_misses_regressions_that_per_case_counting_catches() -> None:
    candidate = run("cand", [False, False] + [True] * 16 + [True, False])  # 85%: 2 broken, 1 fixed
    loose = gate(BASE, candidate, GatePolicy(max_accuracy_drop=0.05, max_regressions=None))
    assert loose.passed
    strict = gate(BASE, candidate, GatePolicy(max_accuracy_drop=0.05, max_regressions=1))
    assert not strict.passed
    assert (strict.regressions, strict.fixes) == (["c0", "c1"], ["c18"])
    assert "2 cases regressed (allowed 1): c0, c1" in strict.summary()


def test_mean_drop_floor_and_missing_cases_each_block() -> None:
    worse = run("worse", [False] * 4 + [True] * 14 + [False, False])  # 70%
    result = gate(BASE, worse, GatePolicy(max_regressions=None))
    assert not result.passed and result.reasons == ["mean exact dropped 20.0% (allowed 2.0%)"]
    floor = gate(BASE, BASE, GatePolicy(min_score=0.95))
    assert floor.reasons == ["mean exact 90.0% is under the floor 95.0%"]
    shorter = run("short", [True] * 18, ids=[f"c{i}" for i in range(18)])  # the two failing cases dropped
    missing = gate(BASE, shorter, GatePolicy())
    assert missing.candidate_score == 1.0 and not missing.passed
    assert missing.reasons == ["cases missing from the candidate run: c18, c19"]
    assert gate(BASE, BASE, GatePolicy()).passed


def test_gate_cli_exit_codes(tmp_path: Path) -> None:
    save_run(BASE, tmp_path / "base.json")
    save_run(run("cand", [False, False] + [True] * 18), tmp_path / "cand.json")
    args = ["gate", str(tmp_path / "base.json"), str(tmp_path / "cand.json")]
    blocked = CliRunner().invoke(app, args)
    assert blocked.exit_code == 1 and blocked.output.startswith("BLOCK")
    assert CliRunner().invoke(app, [*args, "--max-regressions", "-1"]).exit_code == 0
