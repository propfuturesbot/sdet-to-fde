from pathlib import Path

import pytest
from scope_checklist.__main__ import main

PASSING = """\
## Requirements
- R1: Draft replies
  - Owner: Maya Chen
  - Metric: median first-response time, hours
  - Target: <= 4 hours
  - How we test: replay the seed and compute the median
"""


def test_passing_scope_exits_zero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    scope = tmp_path / "scope.md"
    scope.write_text(PASSING, encoding="utf-8")
    assert main([str(scope)]) == 0
    out = capsys.readouterr().out
    assert "R1  Draft replies" in out
    assert "all checks passed" in out


def test_failing_scope_exits_one_and_says_why(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    scope = tmp_path / "scope.md"
    scope.write_text(PASSING.replace("Maya Chen", "TBD"), encoding="utf-8")
    assert main([str(scope)]) == 1
    assert "owned       FAIL  no named owner (Owner: TBD)" in capsys.readouterr().out


def test_missing_file_exits_two(tmp_path: Path) -> None:
    assert main([str(tmp_path / "nope.md")]) == 2
