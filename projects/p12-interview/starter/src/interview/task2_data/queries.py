"""The two timed SQL answers, as strings plus a function that runs each one.

Both are written as a chain of CTEs, one idea per step, so each step can be run and checked on its own.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

# Q1. The top two accounts by ticket count in each region; ties share a rank and are all listed.
TOP_ACCOUNTS_BY_REGION = """
WITH counts AS (
    SELECT a.region, a.id AS account_id, a.name, COUNT(*) AS tickets
    FROM tickets AS t
    JOIN accounts AS a ON a.id = t.account_id
    GROUP BY a.region, a.id, a.name
),
ranked AS (
    SELECT counts.*, ROW_NUMBER() OVER (PARTITION BY region ORDER BY tickets DESC, account_id) AS rank
    FROM counts
)
SELECT region, rank, account_id, name, tickets
FROM ranked
WHERE rank <= :top
ORDER BY region, rank, account_id
"""

# Q2. First-response SLA per priority. A ticket with no agent reply yet has missed its target.
# Times are compared in whole seconds (unixepoch), never as floating-point days, so exactly 60 minutes is 60.
FIRST_RESPONSE_SLA = """
WITH targets (priority, minutes) AS (
    VALUES ('urgent', 60), ('high', 240), ('normal', 480), ('low', 1440)
),
first_reply AS (
    SELECT ticket_id, MIN(at) AS first_at
    FROM ticket_events
    WHERE kind = 'agent_reply'
    GROUP BY ticket_id
),
waits AS (
    SELECT t.priority, g.minutes AS target,
           COALESCE(unixepoch(f.first_at) - unixepoch(t.created_at) <= g.minutes * 60, 0) AS within
    FROM tickets AS t
    JOIN targets AS g ON g.priority = t.priority
    JOIN first_reply AS f ON f.ticket_id = t.id
)
SELECT priority,
       COUNT(*) AS tickets,
       SUM(within) AS within_target,
       ROUND(100.0 * SUM(within) / COUNT(*), 1) AS percent
FROM waits
GROUP BY priority, target
ORDER BY target
"""


@dataclass(frozen=True)
class RankedAccount:
    region: str
    rank: int
    account_id: str
    name: str
    tickets: int


@dataclass(frozen=True)
class SlaRow:
    priority: str
    tickets: int
    within_target: int
    percent: float


def top_accounts_by_region(db: sqlite3.Connection, top: int = 2) -> list[RankedAccount]:
    return [RankedAccount(*row) for row in db.execute(TOP_ACCOUNTS_BY_REGION, {"top": top})]


def first_response_sla(db: sqlite3.Connection) -> list[SlaRow]:
    return [SlaRow(*row) for row in db.execute(FIRST_RESPONSE_SLA)]
