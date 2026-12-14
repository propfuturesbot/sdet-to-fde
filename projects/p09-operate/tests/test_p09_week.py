"""The simulated week behind the weekly quality report, and the 2 a.m. drill behind the alert review."""

from __future__ import annotations

from pathlib import Path

import pytest
from helios_ops.drills import run_drill
from helios_ops.week import WeekResult, simulate_week
from ops_check import render

REPORT = Path(__file__).resolve().parents[3] / "course" / "p09" / "weekly-quality-report.md"


@pytest.fixture(scope="module")
def week() -> WeekResult:
    return simulate_week()


def test_the_week_reproduces_project_5s_routing_and_counts_the_cache(week: WeekResult) -> None:
    r = week.report
    assert (r.tagged, r.escalated) == (399, 273)  # 39 of 57 escalated, every day, as recorded
    assert r.cache_lookups == 420 and r.cache_hits > 0
    assert r.cache_saved_usd > 0 and r.routing_savings_usd > 0
    assert [f.errors for f in r.features] == [0, 0]
    assert r.new_golden_cases == 2  # t10568 and t90003, corrected every day, deduplicated


@pytest.mark.catches("cache-cross-customer")
def test_the_committed_weekly_report_is_generated_from_this_code(week: WeekResult) -> None:
    """Regenerate with `python -m helios_ops week --out course/p09/weekly-quality-report.md`. A cache that
    serves drafts across customers changes the week's numbers (more "hits"): the starter's report differs."""
    assert REPORT.read_text(encoding="utf-8") == render(week.report)


def test_new_production_cases_are_appended_once(tmp_path: Path) -> None:
    golden = tmp_path / "golden.jsonl"
    assert simulate_week(golden, days=2).new_cases == 2
    assert simulate_week(golden, days=2).new_cases == 0


@pytest.mark.parametrize(
    ("scenario", "rule", "within_minutes"),
    [
        ("model-endpoint-down", "errors", 5),
        ("gpu-contention", "slow-answers", 5),
        ("retry-loop", "spend-spike", 15),
        ("bad-release", "thumbs-down", 60),
    ],
)
def test_the_first_alert_for_each_failure(scenario: str, rule: str, within_minutes: float) -> None:
    result = run_drill(scenario)
    assert result.first_rule == rule
    assert result.minutes_to_alert is not None and result.minutes_to_alert <= within_minutes


@pytest.mark.parametrize("scenario", ["cache-leak", "token-bloat"])
def test_what_no_alert_sees(scenario: str) -> None:
    """A leak changes no metric, and doubled spend stays under an absolute threshold: both need something
    other than these alerts (a test; a relative spend rule). Also proves normal traffic raises no alarm."""
    assert run_drill(scenario).first_rule is None
