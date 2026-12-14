"""The local copy: records plus the checkpoint, in one SQLite database.

Records and the checkpoint are written in the same transaction, so after a crash the store either has a page
and the cursor past it, or neither. That is what makes resuming safe.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass

from interview.task1_sync.api import Record

SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    plan TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS checkpoint (
    name TEXT PRIMARY KEY,
    cursor TEXT NOT NULL
);
"""

# Last write wins by updated_at: a replayed or older version changes nothing, so writing a page twice is safe.
UPSERT = """
INSERT INTO records (id, email, plan, updated_at) VALUES (:id, :email, :plan, :updated_at)
ON CONFLICT (id) DO UPDATE SET email = excluded.email, plan = excluded.plan, updated_at = excluded.updated_at
WHERE excluded.updated_at > records.updated_at
"""


@dataclass(frozen=True)
class PageResult:
    inserted: int
    updated: int
    unchanged: int


class RecordStore:
    def __init__(self, path: str = ":memory:", checkpoint_name: str = "records") -> None:
        self._db = sqlite3.connect(path)
        self._db.executescript(SCHEMA)
        self._name = checkpoint_name

    def save_page(self, records: Sequence[Record], cursor: str) -> PageResult:
        """Upsert a page and move the checkpoint, atomically. O(p) for a page of p records."""
        known = self._versions([r.id for r in records])
        inserted = sum(r.id not in known for r in records)
        updated = sum(r.id in known and r.updated_at > known[r.id] for r in records)
        with self._db:
            self._db.executemany(UPSERT, [vars(r) for r in records])
            self._db.execute(
                "INSERT INTO checkpoint (name, cursor) VALUES (?, ?)"
                " ON CONFLICT (name) DO UPDATE SET cursor = excluded.cursor",
                (self._name, cursor),
            )
        return PageResult(inserted, updated, len(records) - inserted - updated)

    def cursor(self) -> str | None:
        row = self._db.execute("SELECT cursor FROM checkpoint WHERE name = ?", (self._name,)).fetchone()
        return row[0] if row else None

    def get(self, record_id: str) -> Record | None:
        row = self._db.execute(
            "SELECT id, email, plan, updated_at FROM records WHERE id = ?", (record_id,)
        ).fetchone()
        return Record(*row) if row else None

    def count(self) -> int:
        return int(self._db.execute("SELECT COUNT(*) FROM records").fetchone()[0])

    def close(self) -> None:
        self._db.close()

    def _versions(self, ids: list[str]) -> dict[str, str]:
        """id -> stored updated_at for the ids on this page: one query, then O(1) lookups."""
        marks = ",".join("?" * len(ids))
        rows = self._db.execute(f"SELECT id, updated_at FROM records WHERE id IN ({marks})", ids)
        return dict(rows.fetchall())
