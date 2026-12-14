"""The three shapes of data the analyzer passes around.

A dataclass gives each record named, typed fields instead of a loose dict, so a typo such as `ticket.stauts`
fails at once (and in mypy) instead of quietly returning nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

# The timestamp format of the Helios export: ISO 8601 in UTC, e.g. 2026-11-10T23:59:26Z.
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


def parse_timestamp(text: str) -> datetime:
    """Turn an export timestamp into a UTC datetime. Raises ValueError for anything else (31/11/2026)."""
    return datetime.strptime(text, TIMESTAMP_FORMAT).replace(tzinfo=UTC)


@dataclass(frozen=True)
class Ticket:
    """One ticket as it appears in the export.

    Values stay as the export's text (ids are labels, not numbers we add up). The creation time is parsed
    only when it is needed, through `created`.
    """

    id: str
    account_id: str
    subject: str
    status: str
    priority: str
    channel: str
    language: str
    created_at: str
    updated_at: str
    tags: tuple[str, ...]

    @property
    def created(self) -> datetime:
        return parse_timestamp(self.created_at)


@dataclass(frozen=True)
class RejectedRow:
    """A row we refused to count, and why. `line` is the line number in the file, so a person can find it."""

    line: int
    reason: str


@dataclass
class Backlog:
    """Everything read from one export: tickets we trust, rows we rejected, how many empty rows we skipped."""

    tickets: list[Ticket] = field(default_factory=list)
    rejected: list[RejectedRow] = field(default_factory=list)
    empty_rows: int = 0
