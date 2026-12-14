"""Scan prompts and log files for personal data, and fail on any hit.

The patterns are the redactor's (projects/p05-classify, redact.py): whatever the redactor would have masked
must never be found in what was sent or logged. Project 5's tests check that the two agree. Placeholders
such as [EMAIL_1] are not hits. Findings show a masked value ("j***@example.net"), so the scanner's own report
never becomes a new leak in a CI log.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

PATTERNS: dict[str, re.Pattern[str]] = {
    "EMAIL": re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+"),
    "CARD": re.compile(r"(?<!\d)\d{4}(?:[ -]?\d{4}){2}[ -]?\d{1,7}(?!\d)"),
    "ORDER": re.compile(r"\bord_\d+\b"),
    "PHONE": re.compile(
        r"(?<![\w+])(?:\+?\d{1,3}[-. ]?)?(?:\(\d{3}\)|\d{3})[-. ]?\d{3}[-. ]?\d{4}(?:\s?x\d{1,6})?(?!\w)"
    ),
}


@dataclass(frozen=True)
class Finding:
    source: str
    line: int
    kind: str
    masked: str

    def __str__(self) -> str:
        return f"{self.source}:{self.line}: {self.kind} {self.masked}"


def mask(value: str) -> str:
    """Keep just enough to find the leak: the first character and an email's domain."""
    if "@" in value:
        local, domain = value.split("@", 1)
        return f"{local[:1]}***@{domain}"
    return value[:1] + "*" * (len(value) - 1)


def scan_text(text: str, source: str = "<text>") -> list[Finding]:
    findings: list[Finding] = []
    for number, line in enumerate(text.splitlines(), start=1):
        claimed: list[tuple[int, int]] = []  # spans already reported, so a card is not also a phone
        for kind, pattern in PATTERNS.items():
            for m in pattern.finditer(line):
                if any(start < m.end() and m.start() < end for start, end in claimed):
                    continue
                claimed.append(m.span())
                findings.append(Finding(source, number, kind, mask(m.group())))
    return findings


def iter_files(paths: Iterable[Path]) -> Iterator[Path]:
    for path in paths:
        yield from (sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else [path])


def scan_paths(paths: Iterable[Path]) -> list[Finding]:
    return [
        finding
        for file in iter_files(paths)
        for finding in scan_text(file.read_text(encoding="utf-8", errors="replace"), str(file))
    ]
