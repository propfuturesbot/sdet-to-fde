"""The chart file: readable text, the Graphite colours, one accent, stable bytes."""

from __future__ import annotations

from pathlib import Path

import pytest
from handoff.chart import ACCENT, draw
from handoff.evidence import Outcome, load_outcome, sentence
from p10_helpers import RUNS


@pytest.fixture
def outcomes() -> list[Outcome]:
    return [
        load_outcome(RUNS / "small.json", "Small model alone"),
        load_outcome(RUNS / "routed.json", "Routed (recommended)"),
        load_outcome(RUNS / "first-prompt-strong.json", "First prompt"),
    ]


def test_p10_the_svg_keeps_its_text_and_marks_only_the_focus_in_amber(
    outcomes: list[Outcome], tmp_path: Path
) -> None:
    svg = draw(outcomes, outcomes[1], tmp_path / "chart.svg").read_text(encoding="utf-8")
    assert sentence(outcomes[1]) in svg  # the title is the sentence, as text
    assert "53 of 57 right" in svg and "55 of 57 right" in svg
    assert "IBM Plex Sans" in svg
    assert svg.lower().count(ACCENT.lower()) == 1  # one accent: the recommended bar


def test_p10_the_svg_is_the_same_bytes_every_time(outcomes: list[Outcome], tmp_path: Path) -> None:
    """No date, no random ids: the committed chart changes only when the numbers do."""
    first = draw(outcomes, outcomes[1], tmp_path / "a.svg").read_bytes()
    second = draw(outcomes, outcomes[1], tmp_path / "b.svg").read_bytes()
    assert first == second
    assert b"<dc:date>" not in first


def test_p10_a_png_is_written_too(outcomes: list[Outcome], tmp_path: Path) -> None:
    assert draw(outcomes, outcomes[0], tmp_path / "chart.png").read_bytes().startswith(b"\x89PNG")


@pytest.mark.catches("unanswered-cases-dropped")
def test_p10_the_chart_shows_unanswered_tickets(outcomes: list[Outcome], tmp_path: Path) -> None:
    svg = draw(outcomes, outcomes[2], tmp_path / "chart.svg").read_text(encoding="utf-8")
    assert "46 of 57 right" in svg
    assert "4 with no answer" in svg


def test_p10_nothing_to_chart_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="nothing to chart"):
        draw([], Outcome("x", 0, 0, 0, ()), tmp_path / "chart.svg")
