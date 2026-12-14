"""The numbers behind the chart: every case in exactly one bucket, and the denominator is the whole set."""

from __future__ import annotations

import pytest
from handoff.evidence import load_outcome, noise_points, outcome, sentence
from p10_helpers import RUNS, case, run_of


def test_p10_the_routed_run_is_55_right_2_wrong_of_57() -> None:
    routed = load_outcome(RUNS / "routed.json", "Routed")
    assert (routed.right, routed.wrong, routed.no_answer, routed.total) == (55, 2, 0, 57)
    assert [c.id for c in routed.misses] == ["t10568", "t90003"]


def test_p10_the_three_setups_match_the_accuracy_report() -> None:
    """course/p05/accuracy-report.md: 93.0%, 98.2%, 96.5%. The chart must agree with the report it backs."""
    rates = {name: load_outcome(RUNS / f"{name}.json", name).rate for name in ("small", "strong", "routed")}
    assert {name: round(rate * 100, 1) for name, rate in rates.items()} == {
        "small": 93.0,
        "strong": 98.2,
        "routed": 96.5,
    }


@pytest.mark.catches("unanswered-cases-dropped")
def test_p10_unanswered_tickets_count_against_the_headline() -> None:
    """The first prompt: the large model never answered four tickets. 46 of 57, not 46 of 53 (86.8%)."""
    first = load_outcome(RUNS / "first-prompt-strong.json", "First prompt")
    assert (first.right, first.wrong, first.no_answer, first.total) == (46, 7, 4, 57)
    assert round(first.rate * 100, 1) == 80.7
    assert (
        sentence(first) == "First prompt: 46 of 57 test tickets right (80.7%), 7 wrong and 4 with no answer."
    )


@pytest.mark.catches("unanswered-cases-dropped")
def test_p10_a_case_that_raised_is_a_failure_not_a_smaller_test() -> None:
    result = outcome(
        run_of(case("a", "x", "x"), case("b", "x", "y"), case("c", "x", "error: Timeout")), "Run"
    )
    assert (result.right, result.wrong, result.no_answer, result.total) == (1, 1, 1, 3)
    assert [c.id for c in result.misses] == ["b", "c"]


def test_p10_a_case_with_some_answers_is_wrong_or_right_not_unanswered() -> None:
    """Repeated runs: one timeout among answers still has answers to judge; the mean score is below 1."""
    result = outcome(run_of(case("a", "x", "x", "error: Timeout"), repeats=2), "Run")
    assert (result.right, result.wrong, result.no_answer) == (0, 1, 0)


def test_p10_the_sentence_leads_with_counts_and_skips_empty_buckets() -> None:
    perfect = outcome(run_of(case("a", "x", "x"), case("b", "y", "y")), "All right")
    assert sentence(perfect) == "All right: 2 of 2 test tickets right (100.0%)."
    assert sentence(perfect, unit="questions").startswith("All right: 2 of 2 questions right")


def test_p10_one_case_is_worth_about_two_points_on_57() -> None:
    assert noise_points(57) == pytest.approx(1.754, abs=0.001)
    assert noise_points(0) == 0.0
