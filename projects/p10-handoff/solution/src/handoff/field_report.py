"""The field report: what we learned at a customer, written so the product team reads it.

A product team reads a short report with evidence and one clear ask; it skims a long one. So the template
has six fixed sections, and `check` holds a filled report to them: every section present and filled in,
no placeholder left, and no more than one page (about 450 words).
"""

from __future__ import annotations

import re

from handoff import markdown

SECTIONS = (
    "What we saw",
    "Who it affects",
    "Evidence",
    "What we did in the field",
    "What we ask the product team",
    "What happens if nothing changes",
)
PLACEHOLDER = "TODO"
MAX_WORDS = 450

_HINTS = (
    "One or two sentences: the problem as the customer met it, in their words where you can.",
    "Which customers, how many users, how often. Say how you know.",
    "Numbers, test names, ticket or case ids. Link the eval run or the failing case.",
    "The workaround you shipped, and what it costs to keep it.",
    "One ask, small enough to say yes to. Say what 'done' looks like.",
    "The cost of waiting: the next customer who will hit it, and when.",
)


def template(title: str = "Field report: <customer>, <topic>") -> str:
    lines = [f"# {title}", "", f"{PLACEHOLDER}: from, to, date. Under one page.", ""]
    for heading, hint in zip(SECTIONS, _HINTS, strict=True):
        lines += [f"## {heading}", "", f"{PLACEHOLDER}: {hint}", ""]
    return "\n".join(lines)


def _section_bodies(text: str) -> dict[str, str]:
    """Heading -> the prose under it (up to the next heading of the same or higher level)."""
    bodies: dict[str, list[str]] = {}
    current: list[str] | None = None
    for _, line in markdown.prose_lines(text):
        if line.startswith("## "):
            current = bodies.setdefault(line[3:].strip(), [])
        elif line.startswith("# "):
            current = None
        elif current is not None:
            current.append(line)
    return {heading: " ".join(lines).strip() for heading, lines in bodies.items()}


def check(text: str) -> list[str]:
    """Everything that keeps this report from being sent, or [] when it is ready."""
    problems: list[str] = []
    bodies = _section_bodies(text)
    for heading in SECTIONS:
        if heading not in bodies:
            problems.append(f"missing section: {heading}")
        elif not bodies[heading]:
            problems.append(f"empty section: {heading}")
    for number, line in markdown.prose_lines(text):
        if re.search(rf"\b{PLACEHOLDER}\b", line):
            problems.append(f"line {number}: placeholder left in")
    words = len(re.findall(r"\w+", text))
    if words > MAX_WORDS:
        problems.append(f"{words} words: cut it to {MAX_WORDS} or fewer (one page)")
    return problems
