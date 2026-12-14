"""The weekly status update: three sections, evidence for every 'done', every problem reported at once."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from handoff.status import StatusError, StatusUpdate, load, parse, render
from p10_helpers import COURSE


def body(*items: dict[str, Any]) -> dict[str, Any]:
    return {"project": "Helios", "week": "week 1", "items": list(items)}


def test_p10_the_committed_status_update_is_generated_from_its_items() -> None:
    assert render(load(COURSE / "status-items.yaml")) == (COURSE / "status-update.md").read_text(
        encoding="utf-8"
    )


def test_p10_every_section_is_there_even_when_empty() -> None:
    text = render(StatusUpdate("Helios", "week 1", ()))
    assert text.count("Nothing this week.") == 3
    assert [line for line in text.splitlines() if line.startswith("## ")] == [
        "## Done",
        "## At risk",
        "## What we need",
    ]


def test_p10_requests_come_soonest_first() -> None:
    update = parse(
        body(
            {"title": "Later", "state": "need", "owner": "the lead", "by": dt.date(2026, 12, 22)},
            {"title": "Sooner", "state": "need", "owner": "the lead", "by": dt.date(2026, 12, 17)},
        )
    )
    text = render(update)
    assert text.index("Sooner") < text.index("Later")
    assert "- **Sooner**, from the lead, by Thu 17 Dec." in text


def test_p10_an_item_without_what_its_state_needs_is_refused_and_all_problems_are_listed() -> None:
    with pytest.raises(StatusError) as caught:
        parse(
            body(
                {"title": "Shipped it", "state": "done"},
                {"title": "Might slip", "state": "at_risk", "risk": "the model is slow"},
                {"title": "A decision", "state": "need", "owner": "the lead"},
                {"title": "Unclear", "state": "maybe"},
                {"title": "Bad date", "state": "need", "owner": "the lead", "by": "next week"},
            )
        )
    assert caught.value.problems == [
        "Shipped it: 'done' needs evidence",
        "Might slip: 'at_risk' needs plan",
        "A decision: 'need' needs by",
        "Unclear: state must be one of done, at_risk, need, not 'maybe'",
        "Bad date: 'by' must be a date like 2026-12-18, not 'next week'",
    ]


def test_p10_the_file_names_its_project_and_week() -> None:
    with pytest.raises(StatusError, match="the file needs 'week'"):
        parse({"project": "Helios", "items": []})
