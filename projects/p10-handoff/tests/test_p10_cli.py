"""python -m handoff: each command, and exit 1 whenever it finds a problem (so CI can gate on it)."""

from __future__ import annotations

from pathlib import Path

import pytest
from handoff.cli import main
from p10_helpers import RUNS, write_package


def runs(*labels: str) -> list[str]:
    files = {"Small": "small.json", "Routed": "routed.json"}
    return [arg for label in labels for arg in ("--run", f"{label}={RUNS / files[label]}")]


def test_p10_chart_writes_the_file_and_prints_the_sentence(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["chart", str(tmp_path / "c.svg"), *runs("Small", "Routed"), "--focus", "Routed"]) == 0
    assert capsys.readouterr().out == "Routed: 55 of 57 test tickets right (96.5%), 2 wrong.\n"
    assert (tmp_path / "c.svg").exists()


def test_p10_an_unknown_focus_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="--focus 'Large'"):
        main(["chart", str(tmp_path / "c.svg"), *runs("Small"), "--focus", "Large"])


def test_p10_build_writes_the_generated_parts_and_checks_the_package(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    package = write_package(tmp_path)
    code = main(
        ["build", str(package), "--root", str(tmp_path), *runs("Small", "Routed"), "--focus", "Routed"]
    )
    assert code == 0, capsys.readouterr().out
    assert {p.name for p in package.iterdir()} >= {"README.md", "evidence.md", "evidence.svg"}
    assert "[Runbook](runbook.md): What this section is for." in (package / "README.md").read_text()


def test_p10_check_exits_1_on_a_broken_package(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    package = write_package(tmp_path)
    (package / "runbook.md").unlink()
    assert main(["check", str(package), "--root", str(tmp_path)]) == 1
    assert "required section missing: Runbook" in capsys.readouterr().out


def test_p10_status_prints_problems_and_exits_1(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    items = tmp_path / "items.yaml"
    items.write_text("project: Helios\nweek: w1\nitems:\n  - {title: Shipped, state: done}\n")
    assert main(["status", str(items)]) == 1
    assert capsys.readouterr().err == "Shipped: 'done' needs evidence\n"


def test_p10_field_report_new_then_check(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    report = tmp_path / "field-report.md"
    assert main(["field-report", "new", "--out", str(report)]) == 0
    assert main(["field-report", "check", str(report)]) == 1
    assert "placeholder left in" in capsys.readouterr().out
