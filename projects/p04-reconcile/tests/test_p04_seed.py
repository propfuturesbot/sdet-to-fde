"""The full Helios seed (built fresh into a temp folder): the numbers lessons 4.28-4.32 quote."""

from __future__ import annotations

from collections import Counter

import pytest
from helios.seed import DUPLICATE_ACCOUNTS
from reconcile.reconcile import reconcile


@pytest.fixture(scope="module")
def result(seeded):
    return reconcile(*seeded)


def test_totals_match(result):
    assert result.totals.helpdesk == result.totals.billing == 2500


def test_first_sight_differences(result):
    assert len(result.raw_differences) == 1118
    assert Counter(d.kind for d in result.raw_differences) == {
        "billing only": 430,
        "helpdesk only": 420,
        "count differs": 268,
    }


def test_data_checks(result):
    assert result.orphan_tickets == []
    assert sorted(c["id"] for c in result.unlinked_customers) == sorted(DUPLICATE_ACCOUNTS.values())


@pytest.mark.catches("timezone-drift")
def test_no_unexplained_difference_on_ordinary_accounts(result):
    touched = set(DUPLICATE_ACCOUNTS) | set(DUPLICATE_ACCOUNTS.values())
    assert [u for u in result.unexplained if u.difference.key not in touched] == []


@pytest.mark.catches("duplicate-customers")
def test_duplicates_merged_into_their_accounts(result):
    assert {m.customer_id: m.account_id for m in result.duplicate_matches} == {
        dup: acc for acc, dup in DUPLICATE_ACCOUNTS.items()
    }
    assert result.totals.account_gaps == []


@pytest.mark.catches("timezone-drift")
@pytest.mark.catches("duplicate-customers")
def test_zero_unexplained_differences(result):
    assert result.unexplained == []
    assert len(result.explained) == len(result.raw_differences)
