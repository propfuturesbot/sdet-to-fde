"""The CLI end to end: run a task named module:factory, show, diff, and the PII scan's exit code."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from eval_runner import TaskOutput
from eval_runner.cli import app
from typer.testing import CliRunner

GOLDEN = '{"id": "a", "input": {"text": "charged twice"}, "expected": "billing", "tags": ["en"]}\n'


def billing_everywhere():  # type: ignore[no-untyped-def]
    """A task factory, as the CLI expects: called once, returns the task."""

    def task(case_input: dict[str, Any]) -> TaskOutput:
        return TaskOutput("billing")

    return task


def login_everywhere():  # type: ignore[no-untyped-def]
    return lambda case_input: TaskOutput("login")


def test_run_show_and_diff(tmp_path: Path) -> None:
    golden = tmp_path / "golden.jsonl"
    golden.write_text(GOLDEN, encoding="utf-8")
    runner = CliRunner()
    for name in ("billing_everywhere", "login_everywhere"):
        result = runner.invoke(
            app,
            [
                "run",
                str(golden),
                "--task",
                f"test_eval_runner_cli:{name}",
                "--scorer",
                "exact",
                "--scorer",
                "fuzzy",
                "--repeats",
                "2",
                "--out",
                str(tmp_path / f"{name}.json"),
            ],
        )
        assert result.exit_code == 0, result.output
    assert "mean_exact" in result.output and "failures (1" in result.output
    assert runner.invoke(app, ["show", str(tmp_path / "billing_everywhere.json")]).exit_code == 0
    diff = runner.invoke(
        app, ["diff", str(tmp_path / "billing_everywhere.json"), str(tmp_path / "login_everywhere.json")]
    )
    assert "0 better, 1 worse" in diff.output


def test_unknown_scorer_is_refused(tmp_path: Path) -> None:
    golden = tmp_path / "golden.jsonl"
    golden.write_text(GOLDEN, encoding="utf-8")
    result = CliRunner().invoke(
        app, ["run", str(golden), "--task", "test_eval_runner_cli:billing_everywhere", "--scorer", "vibes"]
    )
    assert result.exit_code != 0


def test_scan_pii_exit_codes(tmp_path: Path) -> None:
    clean = tmp_path / "clean.log"
    clean.write_text("classify ticket=10038 text='refund for [ORDER_1], mail [EMAIL_1]'\n")
    leaky = tmp_path / "leaky.log"
    leaky.write_text("classify ticket=10038 prompt='mail davidwilliams@example.com'\n")
    runner = CliRunner()
    assert runner.invoke(app, ["scan-pii", str(clean)]).exit_code == 0
    result = runner.invoke(app, ["scan-pii", str(tmp_path)])
    assert result.exit_code == 1
    assert "d***@example.com" in result.output and "davidwilliams" not in result.output
