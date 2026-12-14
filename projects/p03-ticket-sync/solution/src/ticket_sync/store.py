"""Where synced tickets live: a SQLite table keyed by the Helios ticket id, plus a small sync-state table.

The sync and the webhook receiver both write here, and both can see the same ticket more than once (a retried
sync re-reads pages, Helios delivers webhooks at least once, events arrive out of order). So every write is an
UPSERT keyed on the ticket id that keeps the newer `updated_at` (last writer wins, by the source's clock, not
by arrival order). Writing the same ticket twice is then a no-op: the store is idempotent, and everything
upstream is free to retry.
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Literal, Protocol

from ticket_sync.models import Ticket, iso

Outcome = Literal["inserted", "updated", "unchanged", "stale"]

COLUMNS = (
    "id, account_id, subject, body, status, priority, channel, requester_email, language, tags, "
    "created_at, updated_at"
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY,
    account_id TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    status TEXT NOT NULL,
    priority TEXT NOT NULL,
    channel TEXT NOT NULL,
    requester_email TEXT NOT NULL,
    language TEXT NOT NULL,
    tags TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS tickets_updated_at ON tickets (updated_at);
CREATE TABLE IF NOT EXISTS sync_state (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
# The WHERE makes the database itself refuse to overwrite a newer row with an older one.
CURRENT = "SELECT updated_at FROM tickets WHERE id = ?"
SAVE = f"""
INSERT INTO tickets ({COLUMNS}) VALUES ({", ".join("?" * 12)})
ON CONFLICT (id) DO UPDATE SET
    account_id = excluded.account_id, subject = excluded.subject, body = excluded.body,
    status = excluded.status, priority = excluded.priority, channel = excluded.channel,
    requester_email = excluded.requester_email, language = excluded.language, tags = excluded.tags,
    created_at = excluded.created_at, updated_at = excluded.updated_at
WHERE excluded.updated_at > tickets.updated_at
"""


class TicketRepository(Protocol):
    """What the sync and the API need from storage. SQLite today; Postgres could implement the same five
    methods without the callers changing."""

    def upsert_many(self, tickets: Iterable[Ticket]) -> Counter[Outcome]: ...
    def get(self, ticket_id: int) -> Ticket | None: ...
    def list_tickets(
        self, *, status: str | None = None, account_id: str | None = None, limit: int = 100, offset: int = 0
    ) -> list[Ticket]: ...
    def get_state(self, key: str) -> str | None: ...
    def set_state(self, key: str, value: str) -> None: ...


class TicketStore:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    def upsert(self, ticket: Ticket) -> Outcome:
        (outcome,) = self.upsert_many([ticket])
        return outcome

    def upsert_many(self, tickets: Iterable[Ticket]) -> Counter[Outcome]:
        """Write a batch in one transaction and count what happened to each ticket."""
        outcomes: Counter[Outcome] = Counter()
        with self.db:
            for ticket in tickets:
                current = self.db.execute(CURRENT, (ticket.id,)).fetchone()
                self.db.execute(SAVE, _row(ticket))
                outcomes[_outcome(current, iso(ticket.updated_at))] += 1
        return outcomes

    def get(self, ticket_id: int) -> Ticket | None:
        row = self.db.execute(f"SELECT {COLUMNS} FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        return _ticket(row) if row else None

    def list_tickets(
        self, *, status: str | None = None, account_id: str | None = None, limit: int = 100, offset: int = 0
    ) -> list[Ticket]:
        sql = f"SELECT {COLUMNS} FROM tickets WHERE (:status IS NULL OR status = :status)"
        sql += " AND (:account IS NULL OR account_id = :account)"
        sql += " ORDER BY updated_at DESC, id DESC LIMIT :limit OFFSET :offset"
        params = {"status": status, "account": account_id, "limit": limit, "offset": offset}
        return [_ticket(row) for row in self.db.execute(sql, params)]

    def count(self) -> int:
        return int(self.db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0])

    def get_state(self, key: str) -> str | None:
        row = self.db.execute("SELECT value FROM sync_state WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def set_state(self, key: str, value: str) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO sync_state (key, value) VALUES (?, ?) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (key, value),
            )


def _outcome(current: tuple[str] | None, updated_at: str) -> Outcome:
    if current is None:
        return "inserted"
    if updated_at > current[0]:  # ISO strings of fixed width compare in time order
        return "updated"
    return "unchanged" if updated_at == current[0] else "stale"


def _row(t: Ticket) -> tuple[object, ...]:
    return (
        t.id, t.account_id, t.subject, t.body, t.status, t.priority, t.channel, t.requester_email, t.language,
        json.dumps(t.tags), iso(t.created_at), iso(t.updated_at),
    )  # fmt: skip


def _ticket(row: tuple[object, ...]) -> Ticket:
    data = dict(zip([c.strip() for c in COLUMNS.split(",")], row, strict=True))
    data["tags"] = json.loads(str(data["tags"]))
    return Ticket.model_validate(data)
