"""Shared test data: eval cases built by hand, and a small complete handoff package to break on purpose."""

from __future__ import annotations

from pathlib import Path

from eval_runner import CaseResult, RunResult

PROJECT = Path(__file__).resolve().parents[1]
REPO = PROJECT.parents[1]
RUNS = PROJECT / "data" / "runs"
COURSE = REPO / "course" / "p10"

HELIOS_RUNS = {
    "Small model alone": "small.json",
    "Large model alone": "strong.json",
    "Routed (recommended)": "routed.json",
}
HELIOS_FOCUS = "Routed (recommended)"
HELIOS_SOURCE = (
    "Ticket tagging, project 5 golden set: 57 tickets, recorded answers of qwen3:1.7b and qwen3:4b."
)


def case(case_id: str, expected: str, *outputs: str) -> CaseResult:
    score = sum(out == expected for out in outputs) / len(outputs)
    counts = {out: outputs.count(out) for out in outputs}
    return CaseResult(
        id=case_id,
        expected=expected,
        outputs=list(outputs),
        scores={"exact": score},
        agreement=max(counts.values()) / len(outputs),
        cost_usd=0.0,
        input_tokens=0,
        output_tokens=0,
        latency_ms=0.0,
    )


def run_of(*cases: CaseResult, repeats: int = 1) -> RunResult:
    return RunResult(name="test", scorers=["exact"], repeats=repeats, cases=list(cases))


def write_package(root: Path) -> Path:
    """A complete package: every required section and heading, all linked from the index, one nested."""
    from handoff.package import SECTIONS

    package = root / "package"
    for section in SECTIONS:
        path = package / section.path
        path.parent.mkdir(parents=True, exist_ok=True)
        body = "\n\n".join(f"## {h}\n\nSome text." for h in section.headings)
        path.write_text(f"# {section.title}\n\nWhat this section is for.\n\n{body}\n", encoding="utf-8")
    links = "\n".join(f"- [{s.title}]({s.path})" for s in SECTIONS)
    (package / "README.md").write_text(f"# Package\n\n{links}\n", encoding="utf-8")
    return package
