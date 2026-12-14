"""`python -m data_checker --spec specs/helios.json --sqlite helpdesk.db --sqlite billing.db`

Loads the tables the spec names from one or more SQLite files, runs every check, prints a pass/fail table and
exits 1 if any check failed (the contract CI relies on). `--save-snapshot` writes today's numbers; pass that
file as `--previous` next time to check for drift.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from rich.console import Console
from rich.table import Table

from data_checker.checks import CheckResult, Row, run_checks, snapshot
from data_checker.spec import checks_from_spec, drift_columns, load_spec


def load_tables(paths: list[Path], names: list[str]) -> dict[str, list[Row]]:
    """Read each named table from whichever file has it. A table name cannot be a query parameter, so it is
    checked against the file's own list of tables before it goes into the SQL text."""
    tables: dict[str, list[Row]] = {}
    for path in paths:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        present = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        for name in present & (set(names) - tables.keys()):
            tables[name] = [dict(r) for r in conn.execute(f'SELECT * FROM "{name}"')]
        conn.close()
    if missing := set(names) - tables.keys():
        raise SystemExit(f"tables not found in {[str(p) for p in paths]}: {sorted(missing)}")
    return tables


def render(results: list[CheckResult], console: Console) -> None:
    table = Table(title="Data checks")
    for col in ("", "check", "target", "detail", "examples"):
        table.add_column(col)
    for r in results:
        mark = "[green]PASS[/]" if r.passed else "[red]FAIL[/]"
        table.add_row(mark, r.check, r.target, r.detail, ", ".join(map(str, r.examples)))
    console.print(table)
    failed = sum(not r.passed for r in results)
    console.print(f"{len(results) - failed} passed, {failed} failed")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="data_checker", description="Check tables against a spec.")
    parser.add_argument("--spec", type=Path, required=True, help="JSON check spec")
    parser.add_argument(
        "--sqlite", type=Path, action="append", required=True, help="SQLite file (repeatable)"
    )
    parser.add_argument("--previous", type=Path, help="snapshot of an earlier run, to check drift against")
    parser.add_argument("--save-snapshot", type=Path, help="write this run's snapshot here")
    args = parser.parse_args(argv)

    spec = load_spec(args.spec)
    tables = load_tables(args.sqlite, list(spec["tables"]))
    previous = json.loads(args.previous.read_text()) if args.previous else None
    results = run_checks(checks_from_spec(spec, previous), tables)
    render(results, Console(width=160))
    if args.save_snapshot:
        args.save_snapshot.write_text(json.dumps(snapshot(tables, drift_columns(spec)), indent=2) + "\n")
    return 0 if all(r.passed for r in results) else 1
