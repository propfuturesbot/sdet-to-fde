"""Read requirements out of a scope written in Markdown.

The format (what a student writes):

- Requirements live under any heading whose text contains "Requirements". The section ends at the next heading
  of the same or a higher level.
- A requirement is either a top-level list item with indented `Field: value` sub-items:

      - R1: Draft first replies for English tickets
        - Owner: Maya Chen
        - Metric: median first-response time, hours
        - Target: <= 4 hours
        - How we test: replay the seeded tickets and compute the median

  or a row of a Markdown table whose header names the fields (`| ID | Requirement | Owner | Metric | ... |`).
- Recognised fields: Owner, Metric, Target, How we test, Conflicts with, Resolution, Baseline (aliases below).
  Other fields are kept but no rule reads them. A title without an `R<n>` id gets one by position.

The parser is a single pass over the lines, one small state machine (are we inside the section? which
requirement is open?), so it is O(lines) and never backtracks.
"""

from __future__ import annotations

import re
from pathlib import Path

from scope_checklist.model import Requirement

FIELD_ALIASES = {
    "owner": "owner",
    "owned by": "owner",
    "metric": "metric",
    "target": "target",
    "how we test": "how_we_test",
    "how to test": "how_we_test",
    "test": "how_we_test",
    "conflicts with": "conflicts_with",
    "resolution": "resolution",
    "baseline": "baseline",
    "requirement": "title",
    "id": "id",
}

HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
LIST_ITEM = re.compile(r"^(\s*)[-*+]\s+(.*)$")
FIELD = re.compile(r"^\**([A-Za-z][A-Za-z ]*?)\**\s*:\**\s*(.*)$")
REQ_ID = re.compile(r"^\**(R\d+)\**\s*[:.)\-]?\s*", re.IGNORECASE)
TABLE_SEPARATOR = re.compile(r"^\|?\s*:?-{3,}")


def _clean(text: str) -> str:
    return text.replace("**", "").strip()


def _field_name(raw: str) -> str:
    key = " ".join(raw.lower().split())
    return FIELD_ALIASES.get(key, key)


def _cells(line: str) -> list[str]:
    return [_clean(c) for c in line.strip().strip("|").split("|")]


def _new_requirement(text: str, line: int, position: int) -> Requirement:
    text = _clean(text)
    match = REQ_ID.match(text)
    req_id = match.group(1).upper() if match else f"R{position}"
    title = text[match.end() :].strip() if match else text
    return Requirement(id=req_id, title=title, line=line)


def parse_scope(text: str) -> list[Requirement]:
    """Return the requirements of a scope document, in the order they appear."""
    requirements: list[Requirement] = []
    section_level = 0  # 0 = outside the Requirements section
    table_header: list[str] | None = None
    last_field: str | None = None

    for number, line in enumerate(text.splitlines(), start=1):
        if heading := HEADING.match(line):
            level = len(heading.group(1))
            if section_level and level <= section_level:
                section_level = 0
            if "requirement" in heading.group(2).lower():
                section_level = level
            table_header, last_field = None, None
            continue
        if not section_level:
            continue

        if line.lstrip().startswith("|"):
            if table_header is None:
                table_header = [_field_name(c) for c in _cells(line)]
            elif not TABLE_SEPARATOR.match(line.strip()):
                row = dict(zip(table_header, _cells(line), strict=False))
                req = _new_requirement(
                    f"{row.pop('id', '')} {row.pop('title', '')}", number, len(requirements) + 1
                )
                req.fields.update(row)
                requirements.append(req)
            continue
        table_header = None

        if item := LIST_ITEM.match(line):
            indent, content = item.groups()
            if not indent:
                requirements.append(_new_requirement(content, number, len(requirements) + 1))
                last_field = None
            elif requirements and (field := FIELD.match(content)):
                last_field = _field_name(field.group(1))
                requirements[-1].fields[last_field] = _clean(field.group(2))
        elif line.startswith((" ", "\t")) and line.strip() and requirements and last_field:
            # A wrapped field value continues on an indented line.
            fields = requirements[-1].fields
            fields[last_field] = f"{fields[last_field]} {_clean(line)}"

    return requirements


def parse_file(path: str | Path) -> list[Requirement]:
    return parse_scope(Path(path).read_text(encoding="utf-8"))
