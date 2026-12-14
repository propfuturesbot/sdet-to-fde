"""Alert rules: thresholds both ways, minimum samples, windows shared between rules."""

from __future__ import annotations

from pathlib import Path

from ops_check import DEFAULT_RULES, AlertEvaluator, AlertRule
from ops_check.cli import app
from typer.testing import CliRunner

ERRORS = AlertRule("errors", "error", "mean", ">", 0.05, window_s=300, min_samples=20)
QUALITY = AlertRule("quality", "eval_score", "mean", "<", 0.93, window_s=86400, severity="ticket")


def test_an_error_rate_fires_only_with_enough_samples() -> None:
    evaluator = AlertEvaluator([ERRORS])
    for t in range(10):
        evaluator.observe("error", t, 1.0)
    assert evaluator.evaluate(10) == []  # 100% errors, but only 10 calls
    for t in range(10, 30):
        evaluator.observe("error", t, 0.0)
    [alert] = evaluator.evaluate(30)  # 10 of 30
    assert alert.rule == "errors" and round(alert.value, 3) == 0.333
    assert "mean(error) over 5 min > 0.05" in alert.message
    assert evaluator.evaluate(400) == []  # all of it has left the window


def test_a_low_eval_score_fires_and_unwatched_metrics_are_ignored() -> None:
    evaluator = AlertEvaluator([QUALITY])
    evaluator.observe("eval_score", 0, 0.965)
    evaluator.observe("latency_ms", 0, 99999)
    assert evaluator.evaluate(1) == []
    evaluator.observe("eval_score", 2, 0.85)
    [alert] = evaluator.evaluate(3)
    assert (alert.severity, round(alert.value, 4)) == ("ticket", 0.9075)


def test_rules_on_the_same_metric_and_window_share_one_window() -> None:
    p95 = AlertRule("p95", "latency_ms", "p95", ">", 5000, window_s=300)
    p50 = AlertRule("p50", "latency_ms", "p50", ">", 5000, window_s=300)
    evaluator = AlertEvaluator([p95, p50])
    for t in range(100):
        evaluator.observe("latency_ms", t, 1000.0 if t < 90 else 9000.0)
    assert [a.rule for a in evaluator.evaluate(100)] == ["p95"]
    assert len({id(w) for ws in evaluator._by_metric.values() for w in ws}) == 1


def test_the_default_rules_cover_cost_latency_errors_and_quality() -> None:
    assert {r.metric for r in DEFAULT_RULES} >= {"cost_usd", "latency_ms", "error", "eval_score"}


def test_alerts_cli_replays_events(tmp_path: Path) -> None:
    lines = [f'{{"t": {t}, "metric": "error", "value": 1}}' for t in range(25)]
    events = tmp_path / "events.jsonl"
    events.write_text("\n".join(lines) + "\n")
    result = CliRunner().invoke(app, ["alerts", str(events)])
    assert result.exit_code == 0 and "errors:" in result.output and result.output.count("errors:") == 1
    events.write_text('{"t": 0, "metric": "error", "value": 0}\n')
    assert "no alert fired" in CliRunner().invoke(app, ["alerts", str(events)]).output
