"""The golden dataset (tests/golden/*.sql): ten tickets, four accounts, every number worked out by hand."""

from __future__ import annotations

import pytest
from reconcile.reconcile import (
    DUPLICATE_CUSTOMERS,
    TIMEZONE_DRIFT,
    Difference,
    DuplicateMatch,
    find_duplicate_customers,
    hint,
    local_day,
    normalise_name,
    reconcile,
    ticket_day,
    utc_day,
)

DELTA = DuplicateMatch(
    "cus_9104", "Delta Robotics Inc", "acc_0004", "Delta Robotics", "delta robotics", "America/New_York"
)


@pytest.fixture(scope="module")
def result(golden):
    return reconcile(*golden)


def test_totals_match_even_though_rows_do_not(result):
    assert (result.totals.helpdesk, result.totals.billing) == (10, 10)


def test_first_sight_differences(result):
    assert result.raw_differences == [
        Difference("acc_0001", "2026-11-03", 2, 1),
        Difference("acc_0001", "2026-11-04", 0, 1),
        Difference("acc_0002", "2026-11-03", 1, 2),
        Difference("acc_0002", "2026-11-04", 2, 1),
        Difference("acc_0004", "2026-11-03", 2, 1),
        Difference("cus_9104", "2026-11-03", 0, 1),
    ]
    assert [d.kind for d in result.raw_differences[:2]] == ["count differs", "billing only"]


def test_the_same_instant_is_three_different_days():
    instant = "2026-11-03 23:45:00"
    assert utc_day(instant, "UTC") == "2026-11-03"
    assert local_day(instant, "Asia/Kolkata") == "2026-11-04"
    assert local_day(instant, "America/Los_Angeles") == "2026-11-03"
    assert local_day("2026-11-04T03:30:00Z", "America/Los_Angeles") == "2026-11-03"


@pytest.mark.catches("timezone-drift")
def test_ticket_counts_on_the_accounts_local_day():
    assert ticket_day("2026-11-03 23:45:00", "Asia/Kolkata") == "2026-11-04"
    assert ticket_day("2026-11-04 03:30:00", "America/Los_Angeles") == "2026-11-03"


@pytest.mark.catches("timezone-drift")
def test_moved_tickets_are_the_evidence(result):
    assert [(m.ticket_id, m.utc_day, m.counted_on) for m in result.moved_tickets] == [
        (102, "2026-11-03", "2026-11-04"),
        (202, "2026-11-04", "2026-11-03"),
    ]


@pytest.mark.catches("timezone-drift")
def test_time_zone_drift_explains_four_rows(result):
    drift = [(e.difference.key, e.difference.day) for e in result.explained if TIMEZONE_DRIFT in e.causes]
    assert drift == [
        ("acc_0001", "2026-11-03"),
        ("acc_0001", "2026-11-04"),
        ("acc_0002", "2026-11-03"),
        ("acc_0002", "2026-11-04"),
    ]


@pytest.mark.catches("duplicate-customers")
def test_duplicate_customer_is_merged_with_evidence(result):
    assert result.duplicate_matches == [DELTA]
    assert result.examples["cus_9104"] == [{"customer_id": "cus_9104", "day": "2026-11-03", "tickets": 1}]
    merged = [
        (e.difference.key, e.difference.day) for e in result.explained if DUPLICATE_CUSTOMERS in e.causes
    ]
    assert merged == [("acc_0004", "2026-11-03"), ("cus_9104", "2026-11-03")]


@pytest.mark.catches("duplicate-customers")
def test_every_account_total_matches_after_merging(result):
    assert result.totals.account_gaps == []


@pytest.mark.catches("timezone-drift")
@pytest.mark.catches("duplicate-customers")
def test_nothing_is_left_unexplained(result):
    assert result.unexplained == []
    assert len(result.explained) == len(result.raw_differences) == 6


def test_unlinked_customers_and_orphans_are_reported(result):
    assert [c["id"] for c in result.unlinked_customers] == ["cus_9104"]
    assert result.orphan_tickets == []


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Delta Robotics Inc", "delta robotics"),
        ("Johnson, Ayala and Jones Inc", "johnson ayala and jones"),
        ("Ferrell Inc Inc", "ferrell"),
        ("  JONES-DAVIS  inc. ", "jones-davis"),
        ("Incline Labs", "incline labs"),
    ],
)
def test_normalise_name(name, key):
    assert normalise_name(name) == key


ACCOUNTS = [
    {"id": "acc_1", "name": "Delta Robotics", "timezone": "America/New_York"},
    {"id": "acc_2", "name": "Echo Media", "timezone": "Europe/Berlin"},
    {"id": "acc_3", "name": "Echo Media", "timezone": "Europe/Berlin"},
]


def test_rule_needs_the_same_time_zone():
    other_tz = {
        "id": "cus_1",
        "name": "Delta Robotics Inc",
        "helpdesk_account_id": None,
        "timezone": "Asia/Tokyo",
    }
    assert find_duplicate_customers([other_tz], ACCOUNTS) == []


def test_rule_never_merges_an_ambiguous_name():
    twice = {
        "id": "cus_2",
        "name": "Echo Media Inc",
        "helpdesk_account_id": None,
        "timezone": "Europe/Berlin",
    }
    assert find_duplicate_customers([twice], ACCOUNTS) == []


@pytest.mark.catches("duplicate-customers")
def test_rule_matches_name_and_time_zone():
    dup = {
        "id": "cus_1",
        "name": "DELTA ROBOTICS, Inc.",
        "helpdesk_account_id": None,
        "timezone": "America/New_York",
    }
    assert [m.account_id for m in find_duplicate_customers([dup], ACCOUNTS)] == ["acc_1"]


def test_hints_point_at_the_likely_cause():
    crossing = {("acc_1", "2026-11-03")}
    assert "second id" in hint(Difference("cus_1", "2026-11-03", 0, 1), {"cus_1"}, crossing)
    assert "time zone" in hint(Difference("acc_1", "2026-11-03", 2, 1), set(), crossing)
    assert "investigate" in hint(Difference("acc_2", "2026-11-03", 2, 1), set(), crossing)
