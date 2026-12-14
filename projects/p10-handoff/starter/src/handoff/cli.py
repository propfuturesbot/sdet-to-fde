"""python -m handoff chart | status | build | check | field-report

    chart OUT --run LABEL=RESULTS ... --focus LABEL     the evidence chart (.svg or .png) and its sentence
    status ITEMS.yaml [--out FILE]                      the weekly status update, in Markdown
    build PACKAGE --run LABEL=RESULTS ... --focus LABEL write a package's generated parts, then check it
    check PACKAGE [--root DIR]                          is the package complete? (exit 1 if not)
    field-report new [--out FILE] | check FILE          the field report template, or check a filled one

RESULTS is a results file of the eval runner (`python -m eval_runner run ... --out`). Commands that find
problems print them and exit 1, so they can gate a pull request.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from handoff import field_report, package, status
from handoff.chart import draw
from handoff.evidence import Outcome, load_outcome, sentence


def _outcomes(runs: Sequence[str], focus: str) -> tuple[list[Outcome], Outcome]:
    outcomes: list[Outcome] = []
    for spec in runs:
        label, sep, path = spec.partition("=")
        if not sep:
            raise SystemExit(f"--run takes LABEL=RESULTS_FILE, got {spec!r}")
        outcomes.append(load_outcome(Path(path), label))
    chosen = [o for o in outcomes if o.label == focus]
    if not chosen:
        raise SystemExit(f"--focus {focus!r} is not one of the --run labels")
    return outcomes, chosen[0]


def _write(text: str, out: Path | None) -> None:
    if out:
        out.write_text(text, encoding="utf-8")
        print(f"wrote {out}")
    else:
        print(text, end="")


def _report(report: package.Report) -> int:
    for problem in report.problems:
        print(problem)
    print(f"{len(report.visited)} files read, {len(report.problems)} problem(s)")
    return 0 if report.ok else 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="handoff", description="Handoff evidence and packages.")
    sub = parser.add_subparsers(dest="command", required=True)

    def runs(p: argparse.ArgumentParser) -> None:
        p.add_argument("--run", action="append", required=True, metavar="LABEL=RESULTS")
        p.add_argument("--focus", required=True, help="the label the sentence is about")
        p.add_argument("--source", default="", help="one line under the chart: what was measured")

    chart = sub.add_parser("chart")
    chart.add_argument("out", type=Path)
    runs(chart)

    stat = sub.add_parser("status")
    stat.add_argument("items", type=Path)
    stat.add_argument("--out", type=Path)

    build = sub.add_parser("build")
    build.add_argument("package", type=Path)
    build.add_argument("--title", default="Handoff package")
    build.add_argument("--root", type=Path, default=Path.cwd(), help="links may point anywhere in here")
    runs(build)

    chk = sub.add_parser("check")
    chk.add_argument("package", type=Path)
    chk.add_argument("--root", type=Path, default=Path.cwd())

    field = sub.add_parser("field-report")
    field.add_argument("action", choices=["new", "check"])
    field.add_argument("file", type=Path, nargs="?")
    field.add_argument("--out", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    match args.command:
        case "chart":
            outcomes, focus = _outcomes(args.run, args.focus)
            draw(outcomes, focus, args.out, note=args.source)
            print(sentence(focus))
            return 0
        case "status":
            try:
                _write(status.render(status.load(args.items)), args.out)
            except status.StatusError as err:
                print("\n".join(err.problems), file=sys.stderr)
                return 1
            return 0
        case "build":
            outcomes, focus = _outcomes(args.run, args.focus)
            for path in package.build(args.package, outcomes, focus, title=args.title, source=args.source):
                print(f"wrote {path}")
            return _report(package.check(args.package, args.root))
        case "check":
            return _report(package.check(args.package, args.root))
        case _:  # field-report
            if args.action == "new":
                _write(field_report.template(), args.out)
                return 0
            if args.file is None:
                raise SystemExit("field-report check needs a FILE")
            problems = field_report.check(args.file.read_text(encoding="utf-8"))
            print("\n".join(problems) or "ready to send")
            return 1 if problems else 0
