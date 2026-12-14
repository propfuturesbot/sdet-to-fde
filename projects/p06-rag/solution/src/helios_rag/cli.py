"""`python -m helios_rag report | index | ask "question" [--role customer]`."""

from __future__ import annotations

import argparse
import json

from helios_rag.assistant import Settings, build_assistant, help_centre, nomic_knowledge_base
from helios_rag.parse import parse_report


def report() -> None:
    """The parser report: look at it before trusting retrieval (a flattened table shows up here first)."""
    print(f"{'document':42} {'chars':>6} {'headings':>8} {'tables':>6}  warnings")
    for r in parse_report(help_centre()):
        print(f"{r.slug:42} {r.chars:>6} {r.headings:>8} {r.tables:>6}  {'; '.join(r.warnings)}")


def index() -> None:
    kb = nomic_knowledge_base(Settings.from_env())
    print(json.dumps({"documents": len(kb.hashes), "chunks": len(kb.bm25)}, indent=2))


def ask(question: str, role: str) -> None:
    settings = Settings.from_env()
    answer = build_assistant(settings).ask(question, role)
    print(answer.text)
    for n, chunk in answer.cited_sources:
        link = f"{settings.helios_url}{chunk.url}" if chunk.url else "internal, not on the help centre"
        print(f"  [{n}] {chunk.title} ({chunk.section or 'intro'}): {link}")
    if answer.refused:
        print(f"  (refused: {answer.reason})")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="helios_rag", description="Answer questions from the Helios help docs."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("report", help="print the parser report")
    commands.add_parser("index", help="build the index (embeds anything not cached yet)")
    ask_parser = commands.add_parser("ask", help="answer one question")
    ask_parser.add_argument("question")
    ask_parser.add_argument("--role", default="agent", choices=["agent", "customer"])
    args = parser.parse_args(argv)
    if args.command == "report":
        report()
    elif args.command == "index":
        index()
    else:
        ask(args.question, args.role)
