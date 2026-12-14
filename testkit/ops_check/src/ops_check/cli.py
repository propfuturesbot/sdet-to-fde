"""python -m ops_check gate | load-check | alerts | report

    gate BASELINE CANDIDATE        block (exit 1) when the candidate eval run is worse than the baseline
    load-check STATS.csv -t ...    fail (exit 1) if a Locust run breaks a threshold: -t 'TTFT:p95<=1500'
    alerts EVENTS.jsonl            replay {"t", "metric", "value"} events through the default alert rules
    report WEEK.json               render a weekly quality report (JSON in the WeeklyReport shape) as Markdown

Exit codes are the interface: a CI step runs the command and the build fails on 1.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from eval_runner import load_run
from rich.console import Console

from ops_check.alerts import DEFAULT_RULES, AlertEvaluator
from ops_check.gate import GatePolicy, gate
from ops_check.loadtest import Threshold, check, read_stats
from ops_check.report import FeatureWeek, WeeklyReport, render

app = typer.Typer(add_completion=False, help="Production checks: eval gate, load thresholds, alerts, report.")
console = Console()


@app.command("gate")
def gate_cmd(
    baseline: Path,
    candidate: Path,
    max_drop: Annotated[float, typer.Option(help="largest allowed drop of the mean score")] = 0.02,
    max_regressions: Annotated[int, typer.Option(help="cases allowed to go right -> wrong; -1: any")] = 1,
    min_score: Annotated[float | None, typer.Option(help="absolute floor for the mean score")] = None,
) -> None:
    policy = GatePolicy(max_drop, None if max_regressions < 0 else max_regressions, min_score)
    result = gate(load_run(baseline), load_run(candidate), policy)
    console.print(result.summary(), markup=False)
    if not result.passed:
        raise typer.Exit(1)


@app.command("load-check")
def load_check(
    stats: Path,
    threshold: Annotated[list[str], typer.Option("--threshold", "-t", help="e.g. 'TTFT:p95<=1500'")],
) -> None:
    rows = read_stats(stats)
    violations = check(rows, [Threshold.parse(t) for t in threshold])
    for name, row in rows.items():
        console.print(
            f"{name}: {row.requests} requests, {row.failure_rate:.1%} failed, "
            f"p50 {row.percentiles_ms['p50']:g} ms, p95 {row.percentiles_ms['p95']:g} ms",
            markup=False,
        )
    for v in violations:
        console.print(f"[red]FAIL[/red] {v}")
    if violations:
        raise typer.Exit(1)
    console.print(f"[green]PASS[/green] {len(threshold)} threshold(s)")


@app.command()
def alerts(events: Path) -> None:
    """Prints each rule the first time it fires."""
    evaluator = AlertEvaluator(DEFAULT_RULES)
    fired: set[str] = set()
    for line in events.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        evaluator.observe(event["metric"], event["t"], event["value"])
        for alert in evaluator.evaluate(event["t"]):
            if alert.rule not in fired:
                fired.add(alert.rule)
                console.print(f"t={alert.at:g}s {alert.message}", markup=False)
    if not fired:
        console.print("no alert fired")


@app.command()
def report(
    week: Path, out: Annotated[Path | None, typer.Option(help="Markdown file to write")] = None
) -> None:
    body = json.loads(week.read_text(encoding="utf-8"))
    body["features"] = [FeatureWeek(**f) for f in body["features"]]
    body["top_customers"] = [tuple(pair) for pair in body.get("top_customers", [])]
    text = render(WeeklyReport(**body))
    if out:
        out.write_text(text, encoding="utf-8")
        console.print(f"report written to {out}")
    else:
        console.print(text, markup=False)
