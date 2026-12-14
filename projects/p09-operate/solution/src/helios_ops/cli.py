"""python -m helios_ops serve | week | drills | release

serve            the assistant over HTTP on localhost, with stand-in models (for the load test)
week             simulate a production week and write the weekly quality report
drills           the 2 a.m. drill: which alert fires first for each failure, and when
release RUN      the release gate: a candidate eval run against the pinned baseline (exit 1 = blocked)
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer
import uvicorn
from ops_check import render
from rich.console import Console
from rich.table import Table

from helios_ops.assistant import Assistant
from helios_ops.costs import Budget, CostLedger, SpendGuard
from helios_ops.drills import SCENARIOS, run_all
from helios_ops.release import check_release
from helios_ops.service import create_app
from helios_ops.sim import SlowStreamModel, recorded_taggers
from helios_ops.telemetry import JsonFormatter, Telemetry
from helios_ops.week import default_accounts, simulate_week

app = typer.Typer(add_completion=False, help="The Helios assistant, operated.")
console = Console()


@app.command()
def serve(
    port: Annotated[int, typer.Option()] = 8109,
    ttft: Annotated[float, typer.Option(help="stand-in model: seconds to the first chunk")] = 0.3,
    chunk: Annotated[float, typer.Option(help="stand-in model: seconds between chunks")] = 0.02,
    customers: Annotated[int, typer.Option(help="accounts acc_0001.. that may call")] = 60,
) -> None:
    """Serve on 127.0.0.1 only: this is a test target, not a deployment."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.WARNING, handlers=[handler])
    small, strong = recorded_taggers()
    ids = [f"acc_{i:04d}" for i in range(1, customers + 1)]
    assistant = Assistant(
        small=small,
        strong=strong,
        drafter=SlowStreamModel(ttft_s=ttft, chunk_s=chunk),
        accounts=default_accounts(ids),
        telemetry=Telemetry(),
        guard=SpendGuard(CostLedger(), {}, default=Budget(limit_usd=1_000.0)),
    )
    uvicorn.run(create_app(assistant), host="127.0.0.1", port=port, log_level="warning")


@app.command()
def week(
    out: Annotated[Path, typer.Option(help="Markdown report to write")] = Path("weekly-quality-report.md"),
    json_out: Annotated[Path | None, typer.Option(help="the report's numbers as JSON")] = None,
    golden_out: Annotated[Path | None, typer.Option(help="append new production cases to this JSONL")] = None,
) -> None:
    result = simulate_week(golden_out)
    out.write_text(render(result.report), encoding="utf-8")
    if json_out:
        json_out.write_text(json.dumps(asdict(result.report), indent=1) + "\n", encoding="utf-8")
    console.print(f"report written to {out}")


@app.command()
def drills() -> None:
    table = Table(title="2 a.m. drill: the first alert after the fault")
    for column in ("scenario", "what broke", "first alert", "minutes after"):
        table.add_column(column)
    for r in run_all():
        minutes = "-" if r.minutes_to_alert is None else f"{r.minutes_to_alert:g}"
        table.add_row(r.scenario, SCENARIOS[r.scenario], r.first_rule or "nothing fires", minutes)
    console.print(table)


@app.command()
def release(candidate: Path) -> None:
    result = check_release(candidate)
    console.print(result.summary(), markup=False)
    if not result.passed:
        raise typer.Exit(1)
