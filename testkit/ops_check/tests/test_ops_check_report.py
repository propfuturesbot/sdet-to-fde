"""The weekly report: every number with its denominator, and the CLI that renders it from JSON."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from ops_check import FeatureWeek, WeeklyReport, render
from ops_check.cli import app
from typer.testing import CliRunner

WEEK = WeeklyReport(
    service="Example assistant",
    period="week 1",
    features=[FeatureWeek("tag", 400, 4, 2500, 9000, 5.0), FeatureWeek("draft", 200, 0, 1800, 4000, 2.5)],
    eval_score=0.95,
    eval_baseline=0.96,
    eval_cases=57,
    thumbs_up=90,
    thumbs_down=10,
    drafts_sent=180,
    mean_edit_ratio=0.12,
    heavy_edits=9,
    escalated=100,
    tagged=400,
    routing_savings_usd=1.5,
    cache_hits=50,
    cache_lookups=200,
    cache_saved_usd=0.6,
    top_customers=[("acc_0001", 3.0)],
    alerts=["errors: fired once"],
)


def test_render() -> None:
    text = render(WEEK)
    assert text.startswith("# Weekly quality report: Example assistant, week 1\n")
    assert "Eval score 95.0% on 57 golden cases (baseline 96.0%)" in text
    assert "Thumbs down on 10.0% of 100 ratings" in text
    assert "| tag | 400 | 4 (1.0%) | 2.5 s | 9.0 s | $5.00 |" in text
    assert "Spend $7.50" in text and "300 of 400 tickets" in text and "50 hits of 200 lookups (25.0%)" in text
    assert "- errors: fired once" in text


def test_no_data_is_not_a_division_by_zero() -> None:
    empty = WeeklyReport("s", "p", [], 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
    assert "n/a" in render(empty) and "- none" in render(empty)


def test_report_cli(tmp_path: Path) -> None:
    week = tmp_path / "week.json"
    week.write_text(json.dumps(asdict(WEEK)))
    out = tmp_path / "report.md"
    result = CliRunner().invoke(app, ["report", str(week), "--out", str(out)])
    assert result.exit_code == 0
    assert out.read_text() == render(WEEK)
