"""Turn a Backlog into the numbers Helios asked for. Pure functions: tickets in, plain data out, no printing.

Counting uses a hash map (collections.Counter): one pass over n tickets, O(1) per ticket, O(n) in total.
Comparing every ticket with every other ticket in nested loops would be O(n^2) for the same answer.
"""

from __future__ import annotations

import heapq
from collections import Counter
from datetime import date
from typing import Any

from ticket_analyzer.models import Backlog, Ticket

BACKLOG_STATUSES = ("open", "pending")


def count_by(tickets: list[Ticket], column: str) -> dict[str, int]:
    """Tickets per value of `column`, largest first; ties in name order so the output never shuffles."""
    counts = Counter(getattr(ticket, column) for ticket in tickets)
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def latest_created(tickets: list[Ticket]) -> date:
    """The day of the newest ticket: the default "as of" date, so ages do not depend on when you run this."""
    if not tickets:
        raise ValueError("no valid tickets, so there is no latest date: give an as-of date")
    return max(ticket.created for ticket in tickets).date()


def oldest_open(tickets: list[Ticket], as_of: date, limit: int = 10) -> list[dict[str, Any]]:
    """The `limit` oldest open tickets with their age in days on `as_of`.

    heapq.nsmallest keeps only `limit` tickets while it scans: O(n log k) for k = 10, instead of sorting all
    n tickets in O(n log n) and throwing most of them away.
    """
    open_tickets = [ticket for ticket in tickets if ticket.status == "open"]
    oldest = heapq.nsmallest(limit, open_tickets, key=lambda ticket: (ticket.created, ticket.id))
    return [
        {
            "id": ticket.id,
            "account_id": ticket.account_id,
            "subject": ticket.subject,
            "priority": ticket.priority,
            "created_at": ticket.created_at,
            "age_days": (as_of - ticket.created.date()).days,
        }
        for ticket in oldest
    ]


def top_accounts(tickets: list[Ticket], limit: int = 10) -> list[dict[str, Any]]:
    """The accounts with the most tickets."""
    counts = count_by(tickets, "account_id")
    return [{"account_id": account, "tickets": n} for account, n in list(counts.items())[:limit]]


def summarise(backlog: Backlog, as_of: date | None = None) -> dict[str, Any]:
    """Every number of the backlog summary, as plain data the report (or a JSON consumer) can use."""
    tickets = backlog.tickets
    if as_of is None:
        as_of = latest_created(tickets)
    by_status = count_by(tickets, "status")
    backlog_counts = {status: by_status.get(status, 0) for status in BACKLOG_STATUSES}
    return {
        "as_of": as_of.isoformat(),
        "total_tickets": len(tickets),
        "empty_rows_skipped": backlog.empty_rows,
        "rejected_rows": [{"line": row.line, "reason": row.reason} for row in backlog.rejected],
        "backlog": {**backlog_counts, "total": sum(backlog_counts.values())},
        "by_status": by_status,
        "by_priority": count_by(tickets, "priority"),
        "by_channel": count_by(tickets, "channel"),
        "by_language": count_by(tickets, "language"),
        "oldest_open": oldest_open(tickets, as_of),
        "top_accounts": top_accounts(tickets),
    }
