"""`python -m scope_checklist path/to/scope.md`: print the report; exit 1 if anything failed, 2 on a bad path.

The exit code is the contract a CI job or a test relies on; the printed report is for the person.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scope_checklist.checklist import render, run_checklist
from scope_checklist.parser import parse_file


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="scope_checklist", description="Check a scope: testable, measurable, owned."
    )
    parser.add_argument("scope", type=Path, help="the scope Markdown file")
    args = parser.parse_args(argv)
    if not args.scope.is_file():
        print(f"no such file: {args.scope}", file=sys.stderr)
        return 2
    requirements = parse_file(args.scope)
    findings = run_checklist(requirements)
    print(render(requirements, findings))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
