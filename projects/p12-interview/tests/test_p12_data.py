"""Task 2: the two timed queries against the hand-checked fixture, and the deduplication job."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from interview.task2_data.dedupe import Contact, dedupe, load_contacts, match_keys
from interview.task2_data.queries import RankedAccount, SlaRow, first_response_sla, top_accounts_by_region


@pytest.mark.catches("ties-dropped")
def test_p12_sql_top_accounts_keep_ties(support_db: sqlite3.Connection) -> None:
    assert top_accounts_by_region(support_db) == [
        RankedAccount("apac", 1, "acc_07", "Gale Foods", 1),
        RankedAccount("eu", 1, "acc_01", "Alder Freight", 4),
        RankedAccount("eu", 2, "acc_02", "Birch Dental", 3),
        RankedAccount("eu", 2, "acc_03", "Cedar Books", 3),
        RankedAccount("us", 1, "acc_05", "Elm Studio", 2),
        RankedAccount("us", 2, "acc_06", "Fern Legal", 1),
    ]


def test_p12_sql_top_one_per_region(support_db: sqlite3.Connection) -> None:
    leaders = [(a.region, a.account_id) for a in top_accounts_by_region(support_db, top=1)]
    assert leaders == [("apac", "acc_07"), ("eu", "acc_01"), ("us", "acc_05")]


def test_p12_sql_rank_leaves_a_gap_after_a_tie(support_db: sqlite3.Connection) -> None:
    """EU counts are 4, 3, 3, 1: ranks 1, 2, 2, 4. The top three is three accounts, not four."""
    eu = [a.account_id for a in top_accounts_by_region(support_db, top=3) if a.region == "eu"]
    assert eu == ["acc_01", "acc_02", "acc_03"]


@pytest.mark.catches("unanswered-dropped")
def test_p12_sql_sla_counts_unanswered_tickets_as_missed(support_db: sqlite3.Connection) -> None:
    assert first_response_sla(support_db) == [
        SlaRow("urgent", 4, 2, 50.0),
        SlaRow("high", 4, 1, 25.0),
        SlaRow("normal", 4, 2, 50.0),
        SlaRow("low", 3, 2, 66.7),
    ]


def test_p12_sql_sla_ignores_notes_and_later_replies(support_db: sqlite3.Connection) -> None:
    """Ticket 2's note at 10 minutes is not a reply; ticket 3's second reply does not replace the first."""
    support_db.execute("DELETE FROM tickets WHERE id NOT IN (2, 3)")
    rows = {row.priority: row.within_target for row in first_response_sla(support_db)}
    assert rows == {"urgent": 0, "high": 1}


def test_p12_data_match_keys_normalise_email_and_phone() -> None:
    contact = Contact("x", "X", " Ana.Ruiz@Example.com ", "+1 (555) 010-0001", "2026-01-01T00:00:00Z")
    assert match_keys(contact) == ["email:ana.ruiz@example.com", "phone:5550100001"]


def test_p12_data_short_phones_are_not_identities() -> None:
    assert match_keys(Contact("x", "X", "", "010-0005", "2026-01-01T00:00:00Z")) == []


@pytest.mark.catches("bridge-not-merged")
def test_p12_data_dedupe_merges_through_a_bridging_row(contacts_csv: Path) -> None:
    customers = dedupe(load_contacts(contacts_csv))
    assert [c.merged_ids for c in customers] == [
        ("c1", "c2"),
        ("c10",),
        ("c3", "c4"),
        ("c5", "c6", "c7"),
        ("c8",),
        ("c9",),
    ]


def test_p12_data_survivor_is_newest_with_blanks_filled(contacts_csv: Path) -> None:
    ana = dedupe(load_contacts(contacts_csv))[0].record
    assert (ana.id, ana.email, ana.phone) == ("c2", "ana.ruiz@example.com", "+1 (555) 010-0001")


@pytest.mark.catches("bridge-not-merged")
def test_p12_data_dedupe_is_independent_of_row_order(contacts_csv: Path) -> None:
    rows = load_contacts(contacts_csv)
    assert dedupe(rows) == dedupe(list(reversed(rows)))
