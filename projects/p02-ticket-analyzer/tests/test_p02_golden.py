"""Golden numbers: the exact summary of data/backlog-small.csv, counted by hand.

The sample has 21 data lines: 15 good tickets, 3 empty rows, 2 rows without a status, 1 malformed date and
the header pasted again. "Correct" means: empty rows are skipped, broken rows are rejected and listed, and
only the 15 good tickets are counted.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from ticket_analyzer.load import load_backlog
from ticket_analyzer.summarise import summarise

AS_OF = date(2026, 12, 1)


@pytest.mark.catches("empty-rows-counted")
def test_small_backlog_skips_three_empty_rows(small_backlog_csv: Path) -> None:
    backlog = load_backlog(small_backlog_csv)
    assert backlog.empty_rows == 3
    assert len(backlog.tickets) == 15


@pytest.mark.catches("malformed-rows-miscounted")
def test_small_backlog_rejects_the_broken_rows(small_backlog_csv: Path) -> None:
    rejected = load_backlog(small_backlog_csv).rejected
    assert [(row.line, row.reason) for row in rejected] == [
        (8, "missing status"),
        (10, "repeated header line"),
        (13, "bad created_at date: '31/11/2026'"),
        (21, "missing status"),
    ]


@pytest.mark.catches("status-not-normalised")
def test_small_backlog_status_counts(small_backlog_csv: Path) -> None:
    summary = summarise(load_backlog(small_backlog_csv), as_of=AS_OF)
    assert summary["by_status"] == {"open": 6, "closed": 3, "pending": 3, "solved": 3}
    assert summary["backlog"] == {"open": 6, "pending": 3, "total": 9}


@pytest.mark.catches("status-not-normalised")
def test_small_backlog_oldest_open(small_backlog_csv: Path) -> None:
    oldest = summarise(load_backlog(small_backlog_csv), as_of=AS_OF)["oldest_open"]
    assert [(row["id"], row["age_days"]) for row in oldest] == [
        ("10003", 118),
        ("10012", 62),
        ("10005", 61),
        ("10001", 21),
        ("10008", 3),
        ("10016", 0),
    ]


@pytest.mark.catches("empty-rows-counted")
def test_small_backlog_other_counts(small_backlog_csv: Path) -> None:
    summary = summarise(load_backlog(small_backlog_csv), as_of=AS_OF)
    assert summary["by_priority"] == {"normal": 6, "low": 4, "high": 3, "urgent": 2}
    assert summary["by_channel"] == {"email": 6, "web": 4, "chat": 3, "phone": 2}
    assert summary["by_language"] == {"en": 12, "de": 1, "es": 1, "fr": 1}
    assert summary["top_accounts"][:2] == [
        {"account_id": "acc_0004", "tickets": 4},
        {"account_id": "acc_0023", "tickets": 3},
    ]


@pytest.mark.catches("empty-rows-counted")
def test_full_backlog_headline_numbers(small_backlog_csv: Path) -> None:
    summary = summarise(load_backlog(small_backlog_csv.with_name("backlog.csv")))
    assert summary["as_of"] == "2026-12-01"
    assert summary["total_tickets"] == 2496
    assert summary["empty_rows_skipped"] == 3
    assert len(summary["rejected_rows"]) == 5
    assert summary["backlog"] == {"open": 421, "pending": 195, "total": 616}
