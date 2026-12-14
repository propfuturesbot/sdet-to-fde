"""Loading: good rows become tickets, empty rows are skipped, broken rows are rejected with a reason."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from ticket_analyzer.load import load_backlog


def test_clean_file_loads_every_ticket(clean_csv: Path) -> None:
    backlog = load_backlog(clean_csv)
    assert len(backlog.tickets) == 5
    assert backlog.rejected == []
    assert backlog.tickets[0].id == "1"
    assert backlog.tickets[0].tags == ("login", "auth")


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_backlog(tmp_path / "nope.csv")


def test_missing_columns_are_named(tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_text("id,subject\n1,Hello\n", encoding="utf-8")
    with pytest.raises(ValueError, match="status"):
        load_backlog(path)


def test_repeated_header_is_rejected(write_csv: Callable[[list[str]], Path], good_row: str) -> None:
    lines = [good_row, "id,account_id,subject,status,priority,channel,language,created_at,updated_at,tags"]
    backlog = load_backlog(write_csv(lines))
    assert len(backlog.tickets) == 1
    assert [(row.line, row.reason) for row in backlog.rejected] == [(3, "repeated header line")]


def test_extra_values_are_rejected(write_csv: Callable[[list[str]], Path], good_row: str) -> None:
    backlog = load_backlog(write_csv([good_row + ",surprise"]))
    assert backlog.tickets == []
    assert backlog.rejected[0].reason == "more values than columns"


@pytest.mark.catches("empty-rows-counted")
def test_empty_rows_are_skipped_not_counted(write_csv: Callable[[list[str]], Path], good_row: str) -> None:
    backlog = load_backlog(write_csv([",,,,,,,,,", good_row, ",,,,,,,,,"]))
    assert len(backlog.tickets) == 1
    assert backlog.empty_rows == 2
    assert backlog.rejected == []


@pytest.mark.catches("malformed-rows-miscounted")
@pytest.mark.parametrize(
    ("line", "reason"),
    [
        (
            "7,acc_0001,No status,,normal,email,en,2026-11-01T09:00:00Z,2026-11-01T10:00:00Z,",
            "missing status",
        ),
        ("7,acc_0001,Day first,open,normal,email,en,31/11/2026,2026-11-01T10:00:00Z,", "bad created_at"),
        ("7,acc_0001,No date,open,normal,email,en,,2026-11-01T10:00:00Z,", "bad created_at"),
        (
            "7,acc_0001,Made up,escalated,normal,email,en,2026-11-01T09:00:00Z,2026-11-01T10:00:00Z,",
            "unknown",
        ),
        (",acc_0001,No id,open,normal,email,en,2026-11-01T09:00:00Z,2026-11-01T10:00:00Z,", "id"),
    ],
)
def test_malformed_row_is_rejected_with_a_reason(
    write_csv: Callable[[list[str]], Path], good_row: str, line: str, reason: str
) -> None:
    backlog = load_backlog(write_csv([good_row, line]))
    assert len(backlog.tickets) == 1, "a malformed row must not be counted as a ticket"
    assert len(backlog.rejected) == 1
    assert backlog.rejected[0].line == 3
    assert reason in backlog.rejected[0].reason
