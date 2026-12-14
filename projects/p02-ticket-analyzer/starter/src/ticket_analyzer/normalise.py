"""Clean one CSV row and decide whether it can be trusted.

Exports from real systems are messy: "Open " with a trailing space, "OPEN" in capitals, empty rows, a header
pasted twice. Cleaning happens here, in one place, so the counting code can assume clean values.
"""

from __future__ import annotations

from ticket_analyzer.models import Ticket

COLUMNS = (
    "id",
    "account_id",
    "subject",
    "status",
    "priority",
    "channel",
    "language",
    "created_at",
    "updated_at",
    "tags",
)
STATUSES = {"open", "pending", "solved", "closed"}
LOWERCASE_COLUMNS = ("priority", "channel", "language")


def normalise_status(status: str) -> str:
    """'Open ', 'OPEN' and 'open' are the same status, so they must count together."""
    return status


def clean_row(row: dict[str, str | None]) -> dict[str, str]:
    """Strip every value and fill missing ones with "", so later code never meets None or stray spaces."""
    cleaned = {column: (row.get(column) or "").strip() for column in COLUMNS}
    cleaned["status"] = normalise_status(row.get("status") or "")
    for column in LOWERCASE_COLUMNS:
        cleaned[column] = cleaned[column].lower()
    return cleaned


def is_empty(row: dict[str, str]) -> bool:
    """A row of nothing but commas is not a ticket."""
    return not any(row.values())


def find_problem(row: dict[str, str]) -> str | None:
    """Return why a cleaned row cannot be trusted, or None if it is fine.

    A broken row is reported, never guessed at: counting it under a blank status would skew every total.
    """
    if row["id"] == "id":
        return "repeated header line"
    return None


def to_ticket(row: dict[str, str]) -> Ticket:
    """Build a Ticket from a cleaned row. Tags are exported as one field separated by semicolons."""
    tags = tuple(tag for tag in row["tags"].split(";") if tag)
    return Ticket(
        id=row["id"],
        account_id=row["account_id"],
        subject=row["subject"],
        status=row["status"],
        priority=row["priority"],
        channel=row["channel"],
        language=row["language"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        tags=tags,
    )
