"""The eval runner's CLI on the golden set, replaying the recorded answers: what a CI job would run."""

from __future__ import annotations

from pathlib import Path

import pytest
from eval_runner import load_run
from eval_runner.cli import app
from ticket_ai.classify import LABELS
from typer.testing import CliRunner


@pytest.mark.catches("non-english-fails")
def test_eval_cli_replays_the_golden_set(
    golden_path: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_MODE", "replay")
    out = tmp_path / "routed.json"
    args = ["run", str(golden_path), "--task", "ticket_ai.evaluate:routed", "--scorer", "exact", "--scorer"]
    args += ["in_set", "--labels", ",".join(LABELS), "--out", str(out)]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    summary = load_run(out).summary()
    assert summary["cases"] == 57 and summary["models"]["qwen3:1.7b"] == 57
    assert summary["mean_in_set"] == 1.0 and summary["mean_exact"] >= 0.9
