"""The command line: `python -m ticket_analyzer data/backlog.csv --format md --as-of 2026-12-01`.

main() takes argv and returns an exit code instead of exiting, so tests can call it like any function.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from ticket_analyzer.load import load_backlog
from ticket_analyzer.report import to_json, to_markdown
from ticket_analyzer.summarise import summarise


def parse_as_of(text: str) -> date:
    """argparse calls this for --as-of; ArgumentTypeError becomes a clear usage error, not a traceback."""
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a date (use YYYY-MM-DD): {text!r}") from None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ticket_analyzer",
        description="Summarise a Helios ticket export: counts, the open backlog, the oldest open tickets.",
        epilog="Example: python -m ticket_analyzer data/backlog.csv --format md --as-of 2026-12-01",
    )
    parser.add_argument("csv_file", type=Path, help="the ticket export (CSV with a header line)")
    parser.add_argument(
        "--format", choices=["md", "json"], default="md", help="md for people (default), json for programs"
    )
    parser.add_argument(
        "--as-of",
        type=parse_as_of,
        help="measure ticket ages on this day, YYYY-MM-DD (default: the newest created_at in the file)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.csv_file.is_file():
        print(f"error: no such file: {args.csv_file}", file=sys.stderr)
        return 2
    try:
        summary = summarise(load_backlog(args.csv_file), args.as_of)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(to_json(summary) if args.format == "json" else to_markdown(summary))
    return 0
