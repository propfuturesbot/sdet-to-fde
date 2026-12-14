"""Parser output checks: catch a broken parse before it silently breaks retrieval.

Parsed documents are text in a small Markdown convention (`## ` headings, `| --- |` table separators). Every
document gets the generic checks; documents with known structure also get expectations (this PDF must keep
two tables, this one must contain "$39").
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

ARTEFACTS = ("(cid:", "�", "\x00")


@dataclass(frozen=True)
class Expectation:
    slug: str
    min_headings: int = 0
    min_tables: int = 0
    must_contain: tuple[str, ...] = ()


@dataclass(frozen=True)
class Finding:
    slug: str
    problem: str


def count_headings(text: str) -> int:
    return sum(1 for line in text.splitlines() if line.startswith("## "))


def count_tables(text: str) -> int:
    return sum(1 for line in text.splitlines() if line.startswith("| ---"))


def check_parsed(
    texts: Mapping[str, str], expectations: Sequence[Expectation] = (), min_chars: int = 200
) -> list[Finding]:
    """`texts` maps document id -> parsed text. Returns every problem found; empty means all checks pass."""
    findings = []
    for slug, text in texts.items():
        if len(text) < min_chars:
            findings.append(Finding(slug, f"only {len(text)} characters"))
        findings += [Finding(slug, f"extraction artefact {a!r}") for a in ARTEFACTS if a in text]
    for exp in expectations:
        if exp.slug not in texts:
            findings.append(Finding(exp.slug, "document missing"))
            continue
        text = texts[exp.slug]
        if (n := count_headings(text)) < exp.min_headings:
            findings.append(Finding(exp.slug, f"{n} headings, expected at least {exp.min_headings}"))
        if (n := count_tables(text)) < exp.min_tables:
            findings.append(Finding(exp.slug, f"{n} tables, expected at least {exp.min_tables}"))
        findings += [Finding(exp.slug, f"missing {s!r}") for s in exp.must_contain if s not in text]
    return findings
