"""The real Part 10 deliverables in course/p10: complete, current with the results, plainly written."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from handoff import field_report
from handoff.evidence import Outcome, load_outcome, sentence
from handoff.package import CHART, check, evidence_markdown, index_markdown
from p10_helpers import COURSE, HELIOS_FOCUS, HELIOS_RUNS, HELIOS_SOURCE, REPO, RUNS

PACKAGE = COURSE / "handoff"
HYPE = re.compile(
    r"\b(seamless(ly)?|revolutionary|game[- ]chang\w*|cutting[- ]edge|best[- ]in[- ]class|world[- ]class"
    r"|supercharg\w*|leverag\w*|effortless(ly)?|magic(al)?|blazing\w*)\b",
    re.IGNORECASE,
)


def helios_outcomes() -> tuple[list[Outcome], Outcome]:
    outcomes = [load_outcome(RUNS / file, label) for label, file in HELIOS_RUNS.items()]
    return outcomes, next(o for o in outcomes if o.label == HELIOS_FOCUS)


def test_p10_the_helios_package_is_complete() -> None:
    report = check(PACKAGE, REPO)
    assert report.ok, "\n".join(map(str, report.problems))


@pytest.mark.catches("nested-broken-link")
def test_p10_every_page_of_the_helios_package_is_read() -> None:
    """The starter's check passes this package without reading extending-the-tests/README.md at all."""
    visited = check(PACKAGE, REPO).visited
    assert sorted(visited) == sorted(p.relative_to(PACKAGE).as_posix() for p in PACKAGE.rglob("*.md"))


def test_p10_the_committed_evidence_matches_the_results_files() -> None:
    """Rebuild with projects/p10-handoff/scripts/build_helios.sh when this fails."""
    outcomes, focus = helios_outcomes()
    expected = evidence_markdown(outcomes, focus, CHART, HELIOS_SOURCE)
    assert (PACKAGE / "evidence.md").read_text(encoding="utf-8") == expected
    assert sentence(focus) in (PACKAGE / CHART).read_text(encoding="utf-8")


def test_p10_the_committed_index_matches_the_sections() -> None:
    expected = index_markdown(PACKAGE, "Helios handoff package")
    assert (PACKAGE / "README.md").read_text(encoding="utf-8") == expected


def test_p10_the_brief_and_the_demo_quote_the_measured_number() -> None:
    for name in ("executive-brief.md", "demo-script.md"):
        assert "55 of 57" in (COURSE / name).read_text(encoding="utf-8"), name


def test_p10_the_field_report_is_ready_to_send() -> None:
    assert field_report.check((COURSE / "field-report.md").read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("path", sorted(COURSE.rglob("*.md")), ids=lambda p: str(p.relative_to(COURSE)))
def test_p10_deliverables_are_plain(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    prose = re.sub(r"```.*?```|`[^`]*`|<!--.*?-->|!\[", "", text, flags=re.DOTALL)
    assert "!" not in prose, "no exclamation marks"
    assert not HYPE.findall(prose)
