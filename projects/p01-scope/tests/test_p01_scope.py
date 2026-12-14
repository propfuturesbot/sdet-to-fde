"""Project 1: the Helios scope must pass the scope checklist.

Tests marked `catches` fail on the starter draft (that is the point: the checklist finds what is wrong) and
pass on the fixed scope.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest
from p01_scope import FOLLOW_UP_EMAIL, SCOPE
from scope_checklist import Finding, Requirement, parse_file, run_checklist


@pytest.fixture(scope="module")
def requirements() -> list[Requirement]:
    return parse_file(SCOPE)


@pytest.fixture(scope="module")
def findings(requirements: list[Requirement]) -> list[Finding]:
    return run_checklist(requirements)


def codes(findings: list[Finding], *wanted: str) -> list[Finding]:
    return [f for f in findings if f.code in wanted]


def test_p01_scope_has_the_one_page_sections() -> None:
    text = SCOPE.read_text(encoding="utf-8").lower()
    for section in (
        "## problem",
        "## first version",
        "## out of scope",
        "## requirements",
        "## risks",
        "## owners",
    ):
        assert section in text, f"missing section {section!r}"


def test_p01_problem_uses_the_customers_numbers() -> None:
    text = SCOPE.read_text(encoding="utf-8")
    assert "2,500 tickets" in text and "120 days" in text


def test_p01_every_requirement_is_parsed(requirements: list[Requirement]) -> None:
    assert len(requirements) >= 4
    assert len({r.id for r in requirements}) == len(requirements), "requirement ids repeat"


def test_p01_cli_exit_code_matches_the_findings(findings: list[Finding]) -> None:
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(p for p in sys.path if p)}
    result = subprocess.run(
        [sys.executable, "-m", "scope_checklist", str(SCOPE)], capture_output=True, text=True, env=env
    )
    assert result.returncode == (1 if findings else 0), result.stdout + result.stderr
    assert "Result:" in result.stdout


@pytest.mark.catches("unmeasurable-requirement")
def test_p01_every_requirement_is_measurable(findings: list[Finding]) -> None:
    assert codes(findings, "unmeasurable-requirement") == []


@pytest.mark.catches("unmeasurable-requirement")
def test_p01_every_requirement_is_testable_without_vague_words(findings: list[Finding]) -> None:
    assert codes(findings, "untestable-requirement", "vague-word") == []


@pytest.mark.catches("no-owner")
def test_p01_every_requirement_has_an_owner(findings: list[Finding]) -> None:
    assert codes(findings, "no-owner") == []


@pytest.mark.catches("hidden-conflict")
def test_p01_conflicts_are_declared_and_resolved(findings: list[Finding]) -> None:
    assert codes(findings, "hidden-conflict", "unresolved-conflict") == []


@pytest.mark.catches("unmeasurable-requirement")
def test_p01_scope_passes_the_whole_checklist(findings: list[Finding]) -> None:
    """The starter has several planted problems, so this fails there whichever one the student fixes first."""
    assert findings == []


def test_p01_follow_up_email_confirms_scope_and_next_steps() -> None:
    if os.environ.get("SDET_TREE") == "starter":
        pytest.skip("the follow-up email is written after the scope passes (lesson 1.28)")
    text = FOLLOW_UP_EMAIL.read_text(encoding="utf-8").lower()
    for must in ("next steps", "not in the first version", "maya", "tom", "ana"):
        assert must in text
