"""python -m eval_runner run | show | diff | scan-pii

    run GOLDEN --task module:factory   score a task on a golden set, print a summary, write a results file
    show RESULTS                       print a saved run again
    diff OLD NEW                       what got better and worse between two runs
    scan-pii PATH...                   fail (exit 1) if any prompt or log file holds personal data

The task is named as `module:factory`: the factory takes no arguments and returns a function from a case's
input to a TaskOutput. That keeps the runner free of any project's code.
"""

from __future__ import annotations

import importlib
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from eval_runner.golden import load_golden
from eval_runner.pii_scanner import scan_paths
from eval_runner.results import RunDiff, diff_runs, load_run, save_run
from eval_runner.runner import RunResult, Task, run_eval
from eval_runner.scorers import ExactMatch, FuzzyMatch, LabelInSet, NormalisedMatch, Scorer

app = typer.Typer(add_completion=False, help="Score model output against a golden set.")
console = Console()


def load_task(spec: str) -> Task:
    module, _, factory = spec.partition(":")
    if not factory:
        raise typer.BadParameter("use module:factory, e.g. ticket_ai.evaluate:small")
    task: Task = getattr(importlib.import_module(module), factory)()
    return task


def make_scorers(names: list[str], labels: list[str]) -> list[Scorer]:
    known: dict[str, Scorer] = {"exact": ExactMatch(), "normalised": NormalisedMatch(), "fuzzy": FuzzyMatch()}
    if labels:
        known["in_set"] = LabelInSet(labels)
    unknown = [n for n in names if n not in known]
    if unknown:
        raise typer.BadParameter(f"unknown scorer(s) {unknown}; choose from {sorted(known)}")
    return [known[n] for n in names]


def print_run(run: RunResult, failures: int = 10) -> None:
    summary = Table(title=f"{run.name}: {len(run.cases)} cases x {run.repeats} runs")
    summary.add_column("metric")
    summary.add_column("value", justify="right")
    for key, value in run.summary().items():
        summary.add_row(key, str(value))
    console.print(summary)

    tags = Table(title=f"mean {run.scorers[0]} by tag")
    tags.add_column("tag")
    tags.add_column(run.scorers[0], justify="right")
    for tag, score in run.by_tag().items():
        tags.add_row(tag, f"{score:.2f}")
    console.print(tags)

    failed = [c for c in run.cases if c.scores[run.scorers[0]] < 1.0]
    if failed:
        table = Table(title=f"failures ({len(failed)}, first {min(failures, len(failed))})")
        for column in ("case", "expected", "answers", "agreement"):
            table.add_column(column)
        for case in failed[:failures]:
            table.add_row(case.id, case.expected, ", ".join(case.outputs), f"{case.agreement:.2f}")
        console.print(table)


def print_diff(diff: RunDiff) -> None:
    table = Table(
        title=f"{diff.scorer}: {len(diff.better)} better, {len(diff.worse)} worse, {diff.unchanged} unchanged"
    )
    for column in ("change", "case", "before", "after", "answers before", "answers after"):
        table.add_column(column)
    for label, changes in (("better", diff.better), ("worse", diff.worse)):
        for c in changes:
            table.add_row(
                label,
                c.id,
                f"{c.before:.2f}",
                f"{c.after:.2f}",
                ", ".join(c.outputs_before),
                ", ".join(c.outputs_after),
            )
    console.print(table)
    for key in diff.summary_after:
        before, after = diff.summary_before.get(key), diff.summary_after[key]
        if before != after:
            console.print(f"{key}: {before} -> {after}")
    for label, ids in (("only in the old run", diff.only_before), ("only in the new run", diff.only_after)):
        if ids:
            console.print(f"{label}: {', '.join(ids)}")


@app.command()
def run(
    golden: Path,
    task: Annotated[str, typer.Option(help="module:factory returning the task")],
    repeats: Annotated[int, typer.Option(min=1, help="runs per case, to measure variance")] = 1,
    scorer: Annotated[list[str] | None, typer.Option(help="scorer (repeatable), first = primary")] = None,
    labels: Annotated[str, typer.Option(help="allowed labels, comma-separated (in_set scorer)")] = "",
    out: Annotated[Path | None, typer.Option(help="results file to write (JSON)")] = None,
    name: Annotated[str, typer.Option(help="a name for this run (default: the task)")] = "",
) -> None:
    scorers = make_scorers(scorer or ["exact"], [x for x in labels.split(",") if x])
    result = run_eval(load_golden(golden), load_task(task), scorers, repeats=repeats, name=name or task)
    print_run(result)
    if out:
        save_run(result, out)
        console.print(f"results written to {out}")


@app.command()
def show(results: Path) -> None:
    print_run(load_run(results))


@app.command()
def diff(old: Path, new: Path) -> None:
    print_diff(diff_runs(load_run(old), load_run(new)))


@app.command("scan-pii")
def scan_pii(paths: list[Path]) -> None:
    findings = scan_paths(paths)
    for finding in findings:
        console.print(str(finding), markup=False)
    if findings:
        console.print(f"[red]{len(findings)} personal-data finding(s)[/red]")
        raise typer.Exit(1)
    console.print("[green]no personal data found[/green]")
