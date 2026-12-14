"""The data the checklist works on: a parsed requirement and a finding about it.

Plain dataclasses on purpose: the parser produces them, the rules only read them. Keeping parsing and judging
apart means a new rule never has to know about Markdown, and a new input format never touches the rules.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Requirement:
    """One requirement from the scope. `fields` keys are normalised field names (see parser.FIELD_ALIASES).

    Mutable only so the parser can add fields line by line; the rules treat it as read-only.
    """

    id: str
    title: str
    line: int
    fields: dict[str, str] = field(default_factory=dict)

    def get(self, name: str) -> str:
        return self.fields.get(name, "").strip()


@dataclass(frozen=True)
class Finding:
    """One problem the checklist found. `code` is stable (tests match on it); `message` is for people."""

    code: str
    requirement_ids: tuple[str, ...]
    message: str
