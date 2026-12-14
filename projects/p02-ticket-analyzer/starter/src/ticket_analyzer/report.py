"""Present a summary: Markdown for a person who has two minutes, JSON for a program.

The report only formats. It computes nothing, so the numbers people read and the numbers the tests check
come from the same summarise() call.
"""

from __future__ import annotations

import json
from typing import Any


def to_json(summary: dict[str, Any]) -> str:
    return json.dumps(summary, indent=2, ensure_ascii=False)


def table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    """A Markdown table as a list of lines."""
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(str(value) for value in row) + " |" for row in rows]
    return lines


def count_table(title: str, counts: dict[str, int], total: int) -> list[str]:
    """A section with one row per value, its count and its share of all tickets."""
    rows = [[value, n, f"{n / total:.0%}" if total else "-"] for value, n in counts.items()]
    return [f"### {title}", "", *table([title, "Tickets", "Share"], rows), ""]


def to_markdown(summary: dict[str, Any]) -> str:
    total = summary["total_tickets"]
    backlog = summary["backlog"]
    rejected = summary["rejected_rows"]
    lines = [
        "# Helios ticket backlog: the two-minute summary",
        "",
        f"As of **{summary['as_of']}**.",
        "",
        "## Headlines",
        "",
        f"- **{total}** tickets in the export.",
        f"- **{backlog['total']}** waiting on the team: "
        f"{backlog['open']} open and {backlog['pending']} pending.",
    ]
    if summary["oldest_open"]:
        oldest = summary["oldest_open"][0]
        lines.append(f"- The oldest open ticket, #{oldest['id']}, is **{oldest['age_days']} days** old.")
    lines += [
        f"- {len(rejected)} rows were rejected and {summary['empty_rows_skipped']} empty rows skipped; "
        "they are not in any number here.",
        "",
        "## Breakdown",
        "",
        *count_table("Status", summary["by_status"], total),
        *count_table("Priority", summary["by_priority"], total),
        *count_table("Channel", summary["by_channel"], total),
        *count_table("Language", summary["by_language"], total),
        "## Oldest open tickets",
        "",
        *table(
            ["Ticket", "Account", "Subject", "Priority", "Age (days)"],
            [
                [row["id"], row["account_id"], row["subject"], row["priority"], row["age_days"]]
                for row in summary["oldest_open"]
            ],
        ),
        "",
        "## Accounts with the most tickets",
        "",
        *table(
            ["Account", "Tickets"], [[row["account_id"], row["tickets"]] for row in summary["top_accounts"]]
        ),
        "",
    ]
    if rejected:
        lines += [
            "## Rejected rows",
            "",
            *table(["Line", "Reason"], [[row["line"], row["reason"]] for row in rejected]),
            "",
        ]
    return "\n".join(lines)
