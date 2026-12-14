"""The command line, tested by calling main() with an argument list and reading what it printed."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from ticket_analyzer.cli import main


def test_help_explains_the_options(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])
    assert exit_info.value.code == 0
    out = capsys.readouterr().out
    assert "--format" in out
    assert "--as-of" in out
    assert "Example:" in out


def test_missing_file_is_a_clear_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(tmp_path / "nope.csv")]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "error: no such file:" in captured.err
    assert "Traceback" not in captured.err


def test_missing_columns_are_a_clear_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "bad.csv"
    path.write_text("id,subject\n1,Hello\n", encoding="utf-8")
    assert main([str(path)]) == 2
    assert "missing columns" in capsys.readouterr().err


@pytest.mark.parametrize("bad_date", ["2026-13-01", "01/12/2026", "soon"])
def test_bad_as_of_is_a_usage_error(
    clean_csv: Path, bad_date: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([str(clean_csv), "--as-of", bad_date])
    assert exit_info.value.code == 2
    assert "not a date (use YYYY-MM-DD)" in capsys.readouterr().err


def test_markdown_is_the_default(clean_csv: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(clean_csv), "--as-of", "2026-12-01"]) == 0
    assert capsys.readouterr().out.startswith("# Helios ticket backlog")


def test_json_output(clean_csv: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(clean_csv), "--format", "json", "--as-of", "2026-12-01"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["as_of"] == "2026-12-01"
    assert summary["total_tickets"] == 5


@pytest.mark.catches("malformed-rows-miscounted")
def test_small_backlog_from_the_command_line(
    small_backlog_csv: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([str(small_backlog_csv), "--format", "json"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["as_of"] == "2026-12-01"
    assert summary["total_tickets"] == 15
    assert len(summary["rejected_rows"]) == 4
