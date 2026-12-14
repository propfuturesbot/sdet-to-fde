"""Write data/backlog.csv: the seeded Helios tickets exported the way real exports look.

Run from the repo root after `uv run helios seed`:

    uv run python projects/p02-ticket-analyzer/scripts/make_backlog.py

The output is deterministic (no randomness: every planted problem sits at a fixed ticket id), so the file is
committed and lessons can quote its numbers. The planted problems are what real exports contain:

- empty rows (only commas) and one blank line;
- rows with a missing status;
- a row with a malformed date, 31/11/2026 (day first, and November has 30 days);
- the header line pasted again in the middle;
- statuses with a trailing space ("Open ") or in mixed case ("OPEN", "Pending").
"""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DATABASE = REPO / "data" / "generated" / "helpdesk.db"
OUTPUT = Path(__file__).resolve().parents[1] / "data" / "backlog.csv"

COLUMNS = [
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
]
MISSING_STATUS_IDS = {10250, 11777, 12404}
MALFORMED_DATE_ID = 11130
EMPTY_ROW_AFTER_IDS = {10400, 11500, 12300}
BLANK_LINE_AFTER_ID = 10900
REPEATED_HEADER_AFTER_ID = 11250


def export_time(stored: str) -> str:
    """SQLite stores '2026-11-10 23:59:26.000000'; the export writes ISO 8601 UTC: '2026-11-10T23:59:26Z'."""
    return stored[:19].replace(" ", "T") + "Z"


def messy_status(ticket_id: int, status: str) -> str:
    """Make some statuses look the way people and other tools type them."""
    if ticket_id % 40 == 7:
        return status.capitalize() + " "
    if ticket_id % 40 == 19:
        return status.upper()
    if ticket_id % 40 == 33:
        return status.capitalize()
    return status


def main() -> None:
    connection = sqlite3.connect(DATABASE)
    query = f"SELECT {', '.join(COLUMNS)} FROM tickets ORDER BY id"
    with OUTPUT.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(COLUMNS)
        for row in connection.execute(query):
            ticket = dict(zip(COLUMNS, row, strict=True))
            ticket_id = ticket["id"]
            ticket["status"] = (
                "" if ticket_id in MISSING_STATUS_IDS else messy_status(ticket_id, ticket["status"])
            )
            ticket["created_at"] = export_time(ticket["created_at"])
            ticket["updated_at"] = export_time(ticket["updated_at"])
            if ticket_id == MALFORMED_DATE_ID:
                ticket["created_at"] = "31/11/2026"
            ticket["tags"] = ";".join(json.loads(ticket["tags"]))
            writer.writerow(ticket[column] for column in COLUMNS)
            if ticket_id in EMPTY_ROW_AFTER_IDS:
                writer.writerow([""] * len(COLUMNS))
            if ticket_id == BLANK_LINE_AFTER_ID:
                file.write("\n")
            if ticket_id == REPEATED_HEADER_AFTER_ID:
                writer.writerow(COLUMNS)
    connection.close()
    print(f"wrote {OUTPUT.relative_to(REPO)}")


if __name__ == "__main__":
    main()
