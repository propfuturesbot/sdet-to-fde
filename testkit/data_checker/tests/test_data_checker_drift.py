"""Drift between two runs: counts and distributions compared with a saved JSON snapshot."""

from __future__ import annotations

import json

import pytest
from data_checker import Drift, run_checks, snapshot
from data_checker.checks import distribution_shift

YESTERDAY = {"tickets": [{"status": "open"}] * 10 + [{"status": "closed"}] * 90}


@pytest.fixture
def saved():
    # Through JSON on purpose: the snapshot must survive being written to disk and read back.
    return json.loads(json.dumps(snapshot(YESTERDAY, {"tickets": ["status"]})))


def test_snapshot_records_counts_and_shares(saved):
    assert saved == {"tickets": {"rows": 100, "columns": {"status": {"closed": 0.9, "open": 0.1}}}}


def test_distribution_shift():
    assert distribution_shift({"a": 0.5, "b": 0.5}, {"a": 0.5, "b": 0.5}) == 0
    assert distribution_shift({"a": 1.0}, {"b": 1.0}) == 1
    assert distribution_shift({"a": 0.9, "b": 0.1}, {"a": 0.7, "b": 0.3}) == pytest.approx(0.2)


def test_same_data_does_not_drift(saved):
    assert run_checks([Drift("tickets", saved, 0.1)], YESTERDAY)[0].passed


def test_row_count_drift(saved):
    today = {"tickets": YESTERDAY["tickets"][:80]}
    result = run_checks([Drift("tickets", saved, 0.1)], today)[0]
    assert (result.passed, result.examples) == (False, ["rows changed 20%"])


def test_distribution_drift(saved):
    today = {"tickets": [{"status": "open"}] * 40 + [{"status": "closed"}] * 60}
    result = run_checks([Drift("tickets", saved, 0.1)], today)[0]
    assert (result.passed, result.examples) == (False, ["status changed 30%"])


def test_small_change_is_within_threshold(saved):
    today = {"tickets": [{"status": "open"}] * 12 + [{"status": "closed"}] * 93}
    assert run_checks([Drift("tickets", saved, 0.1)], today)[0].passed


def test_first_run_has_nothing_to_compare(saved):
    assert run_checks([Drift("orders", saved, 0.1)], {"orders": []})[0].passed
