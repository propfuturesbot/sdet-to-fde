"""Summarising: counts, the open backlog, the oldest open tickets and the busiest accounts."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from ticket_analyzer.load import load_backlog
from ticket_analyzer.models import Backlog, Ticket, parse_timestamp
from ticket_analyzer.summarise import count_by, latest_created, oldest_open, summarise, top_accounts


def make_ticket(
    id: str, status: str = "open", created_at: str = "2026-11-01T09:00:00Z", **fields: str
) -> Ticket:
    values = {
        "account_id": "acc_0001",
        "subject": "s",
        "priority": "normal",
        "channel": "email",
        "language": "en",
    }
    values.update(fields)
    return Ticket(id=id, status=status, created_at=created_at, updated_at=created_at, tags=(), **values)


def test_count_by_counts_and_orders_largest_first() -> None:
    tickets = [make_ticket("1", "open"), make_ticket("2", "closed"), make_ticket("3", "open")]
    assert count_by(tickets, "status") == {"open": 2, "closed": 1}
    assert list(count_by(tickets, "status")) == ["open", "closed"]


def test_count_by_breaks_ties_by_name() -> None:
    tickets = [make_ticket("1", "pending"), make_ticket("2", "closed")]
    assert list(count_by(tickets, "status")) == ["closed", "pending"]


@pytest.mark.parametrize("text", ["2026-11-10T23:59:26Z"])
def test_parse_timestamp_accepts_the_export_format(text: str) -> None:
    assert parse_timestamp(text).isoformat() == "2026-11-10T23:59:26+00:00"


@pytest.mark.parametrize("text", ["31/11/2026", "2026-11-31T10:00:00Z", "2026-11-10", "", "yesterday"])
def test_parse_timestamp_rejects_anything_else(text: str) -> None:
    with pytest.raises(ValueError):
        parse_timestamp(text)


def test_oldest_open_is_sorted_oldest_first_with_ages() -> None:
    tickets = [
        make_ticket("1", created_at="2026-11-20T09:00:00Z"),
        make_ticket("2", created_at="2026-10-01T09:00:00Z"),
        make_ticket("3", "closed", created_at="2026-01-01T09:00:00Z"),
        make_ticket("4", created_at="2026-11-30T23:59:59Z"),
    ]
    oldest = oldest_open(tickets, as_of=date(2026, 12, 1))
    assert [(row["id"], row["age_days"]) for row in oldest] == [("2", 61), ("1", 11), ("4", 1)]


def test_oldest_open_keeps_only_the_limit() -> None:
    tickets = [make_ticket(str(day), created_at=f"2026-11-{day:02d}T09:00:00Z") for day in range(1, 26)]
    oldest = oldest_open(tickets, as_of=date(2026, 12, 1))
    assert len(oldest) == 10
    assert oldest[0]["id"] == "1"
    assert oldest[-1]["id"] == "10"


def test_top_accounts() -> None:
    tickets = [make_ticket(str(n), account_id=f"acc_{n % 3}") for n in range(7)]
    assert top_accounts(tickets, limit=2) == [
        {"account_id": "acc_0", "tickets": 3},
        {"account_id": "acc_1", "tickets": 2},
    ]


def test_default_as_of_is_the_newest_created_at(clean_csv: Path) -> None:
    backlog = load_backlog(clean_csv)
    assert latest_created(backlog.tickets) == date(2026, 11, 30)
    assert summarise(backlog)["as_of"] == "2026-11-30"


def test_no_tickets_needs_an_as_of_date() -> None:
    with pytest.raises(ValueError, match="as-of"):
        summarise(Backlog())


def test_summary_of_a_clean_file(clean_csv: Path) -> None:
    summary = summarise(load_backlog(clean_csv), as_of=date(2026, 12, 1))
    assert summary["total_tickets"] == 5
    assert summary["backlog"] == {"open": 2, "pending": 1, "total": 3}
    assert summary["by_language"] == {"en": 3, "de": 1, "es": 1}
    assert [row["id"] for row in summary["oldest_open"]] == ["4", "1"]
