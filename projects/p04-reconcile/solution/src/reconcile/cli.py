"""Command line for the reconciliation:

    python -m reconcile --helpdesk data/generated/helpdesk.db \
        --billing data/generated/billing.db --out report.md

Writes the Markdown report and, next to it, the same findings as JSON. Exits 1 when a difference is left
unexplained, so a scheduled run (or CI) notices without anyone reading the report.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from reconcile.db import DEFAULT_BILLING, DEFAULT_HELPDESK, Database, PostgresDatabase, SqliteDatabase
from reconcile.reconcile import reconcile
from reconcile.report import to_json, to_markdown


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="reconcile", description="Reconcile helpdesk tickets with billing.")
    parser.add_argument("--helpdesk", type=Path, default=DEFAULT_HELPDESK, help="helpdesk SQLite file")
    parser.add_argument("--billing", type=Path, default=DEFAULT_BILLING, help="billing SQLite file")
    parser.add_argument(
        "--postgres",
        action="store_true",
        help="read billing from Postgres (PG_DSN or PG* env, else compose.yaml)",
    )
    parser.add_argument(
        "--out", type=Path, default=Path("report.md"), help="Markdown report (JSON goes next to it)"
    )
    args = parser.parse_args(argv)

    billing: Database = PostgresDatabase() if args.postgres else SqliteDatabase(args.billing)
    result = reconcile(SqliteDatabase(args.helpdesk), billing)

    args.out.write_text(to_markdown(result))
    args.out.with_suffix(".json").write_text(json.dumps(to_json(result), indent=2) + "\n")
    print(
        f"{len(result.raw_differences)} differences at first sight, {len(result.explained)} explained, "
        f"{len(result.unexplained)} unexplained. Report: {args.out}"
    )
    return 1 if result.unexplained else 0
