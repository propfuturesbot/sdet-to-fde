"""The ticket as this project sees it, and where tickets come from (Helios's helpdesk.db)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel


class Ticket(BaseModel):
    id: int
    account_id: str
    subject: str
    body: str


class TicketSource(Protocol):
    def get(self, ticket_id: int) -> Ticket | None: ...

    def all(self) -> Iterator[Ticket]: ...


class SqliteTickets:
    """Read-only access to a Helios helpdesk.db (written by `helios seed`)."""

    _COLUMNS = "SELECT id, account_id, subject, body FROM tickets"

    def __init__(self, path: Path) -> None:
        if not path.is_file():
            raise FileNotFoundError(f"{path} not found (run `uv run helios seed` first)")
        self._db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
        self._db.row_factory = sqlite3.Row

    def get(self, ticket_id: int) -> Ticket | None:
        row = self._db.execute(f"{self._COLUMNS} WHERE id = ?", (ticket_id,)).fetchone()
        return Ticket(**row) if row else None

    def all(self) -> Iterator[Ticket]:
        for row in self._db.execute(f"{self._COLUMNS} ORDER BY id"):
            yield Ticket(**row)
