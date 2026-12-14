"""Run the rules over a scope and render the result as a readable report."""

from __future__ import annotations

from collections.abc import Sequence

from scope_checklist.model import Finding, Requirement
from scope_checklist.rules import DEFAULT_RULES, Rule

# The per-requirement questions the report answers, in order, and the rule code behind each.
QUESTIONS = (
    ("testable", "untestable-requirement"),
    ("measurable", "unmeasurable-requirement"),
    ("owned", "no-owner"),
    ("vague words", "vague-word"),
)


def run_checklist(
    requirements: Sequence[Requirement], rules: Sequence[Rule] = DEFAULT_RULES
) -> list[Finding]:
    """Every finding from every rule. A scope with no requirements is itself a finding, not a silent pass."""
    if not requirements:
        return [Finding("no-requirements", (), "no requirements found under a 'Requirements' heading")]
    return [finding for rule in rules for finding in rule.check(requirements)]


def render(requirements: Sequence[Requirement], findings: Sequence[Finding]) -> str:
    """Report one block per requirement, then the conflicts, then a one-line verdict."""
    by_key = {(f.code, f.requirement_ids): f for f in findings}
    lines: list[str] = []
    for req in requirements:
        lines.append(f"{req.id}  {req.title}  (line {req.line})")
        for label, code in QUESTIONS:
            finding = by_key.get((code, (req.id,)))
            lines.append(f"    {label:<12}{'FAIL  ' + finding.message if finding else 'ok'}")
    scope_wide = [f for f in findings if f.code not in {code for _, code in QUESTIONS}]
    if scope_wide:
        lines.append("Conflicts and scope problems")
        lines += [f"    FAIL  {f.code} {' vs '.join(f.requirement_ids)}: {f.message}" for f in scope_wide]
    verdict = f"{len(findings)} problem(s)" if findings else "all checks passed"
    lines.append(f"Result: {len(requirements)} requirement(s), {verdict}")
    return "\n".join(lines)
