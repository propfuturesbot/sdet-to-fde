"""Just enough Markdown reading for the checks: headings, links and their line numbers.

Text inside code (fenced blocks and `inline code`) is skipped, because commands and examples in a runbook
are not links and must not be checked as if they were.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_FENCE = re.compile(r"^\s*(```|~~~)")
_INLINE_CODE = re.compile(r"`[^`]*`")
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
# [text](target) and ![alt](target); the target may be <wrapped> and may carry a "title".
_LINK = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
_EXTERNAL = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)  # http:, https:, mailto: ...


@dataclass(frozen=True)
class Link:
    target: str
    line: int

    @property
    def external(self) -> bool:
        return bool(_EXTERNAL.match(self.target))


def prose_lines(text: str) -> list[tuple[int, str]]:
    """(line number, line) for every line outside fenced code, with inline code blanked out."""
    lines: list[tuple[int, str]] = []
    in_fence = False
    for number, line in enumerate(text.splitlines(), start=1):
        if _FENCE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            lines.append((number, _INLINE_CODE.sub("", line)))
    return lines


def headings(text: str) -> list[str]:
    return [m.group(2) for _, line in prose_lines(text) if (m := _HEADING.match(line))]


def links(text: str) -> list[Link]:
    return [Link(m.group(1), number) for number, line in prose_lines(text) for m in _LINK.finditer(line)]


def slug(heading: str) -> str:
    """The anchor GitHub gives a heading: lower case, punctuation dropped, spaces to hyphens."""
    kept = re.sub(r"[^\w\- ]", "", heading.strip().lower())
    return kept.replace(" ", "-")


def summary(text: str) -> str:
    """The first sentence of the first paragraph after the title: the line an index shows for a document."""
    paragraph: list[str] = []
    for _, line in prose_lines(text):
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "|", "-", ">", "!")):
            if paragraph:
                break
            continue
        paragraph.append(stripped)
    first, _, _ = " ".join(paragraph).partition(". ")
    return first.rstrip(".") + "." if first else ""
