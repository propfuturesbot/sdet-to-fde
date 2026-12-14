"""The documents are checked like code: the reference scope passes the scope checklist, the sample
submission's scope fails it exactly where the graded sample says, and every planted problem is listed for
instructors and caught by a test."""

from __future__ import annotations

import re
from pathlib import Path

from quillfield.inbox import build_inbox
from quillfield.planted import PLANTED_NAMES
from scope_checklist import parse_file, run_checklist

CAPSTONE = Path(__file__).resolve().parents[2]
DOC_PROBLEMS = ("binder_codes",)


def findings(path: Path) -> set[tuple[str, tuple[str, ...]]]:
    return {(f.code, f.requirement_ids) for f in run_checklist(parse_file(path))}


def test_the_reference_scope_passes_the_checklist() -> None:
    scope = CAPSTONE / "reference-solution" / "scope.md"
    assert len(parse_file(scope)) == 7
    assert findings(scope) == set()


def test_the_sample_scope_fails_where_the_grading_says() -> None:
    assert findings(CAPSTONE / "grading" / "sample-submission" / "scope.md") == {
        ("vague-word", ("R1",)),
        ("no-owner", ("R3",)),
        ("unmeasurable-requirement", ("R3",)),
        ("untestable-requirement", ("R3",)),
        ("hidden-conflict", ("R2", "R5")),
    }
    graded = (CAPSTONE / "grading" / "sample-graded.md").read_text()
    assert "The scope checklist reports 5 problems" in graded


def test_the_sample_grades_add_up() -> None:
    graded = (CAPSTONE / "grading" / "sample-graded.md").read_text()
    scores = [int(n) for n in re.findall(r"^\| \d\. [^|]+\| (\d+) / \d+ \|", graded, re.MULTILINE)]
    assert len(scores) == 6 and f"**{sum(scores)} / 100**" in graded


def test_every_planted_problem_is_listed_for_instructors_and_caught_by_a_test() -> None:
    planted_doc = (CAPSTONE / "quillfield" / "PLANTED.md").read_text()
    tests = "".join(p.read_text() for p in (CAPSTONE / "reference-solution" / "tests").glob("test_p11_*.py"))
    caught = set(re.findall(r'planted\("(\w+)"\)', tests))
    for name in (*PLANTED_NAMES, *DOC_PROBLEMS):
        assert f"`{name}`" in planted_doc, name
    assert caught >= set(DOC_PROBLEMS)  # the system problems are parametrised in test_p11_probes.py


def test_every_mailbox_trap_is_listed_for_instructors() -> None:
    planted_doc = (CAPSTONE / "quillfield" / "PLANTED.md").read_text()
    _, truths = build_inbox()
    for truth in truths:
        if truth.trap:
            assert truth.email_id in planted_doc, (truth.email_id, truth.trap)
