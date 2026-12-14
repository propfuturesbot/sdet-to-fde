"""Normalising: the same status written differently must count as one status."""

from __future__ import annotations

import pytest
from ticket_analyzer.normalise import clean_row, is_empty, normalise_status


@pytest.mark.parametrize("status", ["open", "pending", "solved", "closed"])
def test_clean_status_is_kept(status: str) -> None:
    assert normalise_status(status) == status


@pytest.mark.catches("status-not-normalised")
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Open ", "open"),
        ("OPEN", "open"),
        (" pending", "pending"),
        ("Closed", "closed"),
        ("SOLVED\t", "solved"),
    ],
)
def test_messy_status_is_normalised(raw: str, expected: str) -> None:
    assert normalise_status(raw) == expected


def test_clean_row_strips_values_and_fills_missing_ones() -> None:
    row = clean_row({"id": " 42 ", "priority": "HIGH", "channel": "Email", "subject": None})
    assert row["id"] == "42"
    assert row["priority"] == "high"
    assert row["channel"] == "email"
    assert row["subject"] == ""
    assert row["tags"] == ""


def test_is_empty() -> None:
    assert is_empty(clean_row({"id": " ", "subject": ""}))
    assert not is_empty(clean_row({"id": "1"}))
