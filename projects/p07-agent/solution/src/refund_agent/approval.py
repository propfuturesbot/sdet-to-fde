"""Refund proposals waiting for a person, and what happens when that person decides.

The agent can only create a proposal. A person approves or rejects it on the approval screen
(approval_app.py); approving issues the refund. The store is SQLite, so proposals survive a restart of the
agent, the screen or both.
"""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

Status = Literal["pending", "approved", "rejected", "issued"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS proposals (
    seq           INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id      TEXT NOT NULL,
    customer_email TEXT NOT NULL,
    amount_cents  INTEGER NOT NULL CHECK (amount_cents > 0),
    currency      TEXT NOT NULL,
    reason        TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'pending',
    created_at    TEXT NOT NULL,
    decided_by    TEXT,
    refund_id     TEXT
);
-- At most one open proposal per order: a looping agent cannot queue the same refund twice.
CREATE UNIQUE INDEX IF NOT EXISTS one_open_proposal_per_order
    ON proposals (order_id) WHERE status IN ('pending', 'approved');
"""


@dataclass(frozen=True)
class Proposal:
    id: str
    order_id: str
    customer_email: str
    amount_cents: int
    currency: str
    reason: str
    status: Status
    created_at: str
    decided_by: str | None = None
    refund_id: str | None = None


class DuplicateProposal(Exception):
    """The order already has a proposal waiting for a person."""


class ProposalStateError(Exception):
    """The decision does not fit the proposal's state (approving a rejected one, for example)."""


def _proposal(row: sqlite3.Row) -> Proposal:
    data = dict(row)
    return Proposal(id=f"prop_{data.pop('seq'):04d}", **data)


def _seq(proposal_id: str) -> int:
    return int(proposal_id.removeprefix("prop_"))


class ProposalStore:
    def __init__(
        self, path: str | Path = ":memory:", *, now: Callable[[], datetime] = lambda: datetime.now(UTC)
    ) -> None:
        # One connection shared by Streamlit's threads; the lock makes each statement-and-read atomic.
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self._now = now
        self._lock = threading.Lock()

    def create(
        self, order_id: str, customer_email: str, amount_cents: int, currency: str, reason: str
    ) -> Proposal:
        with self._lock:
            try:
                with self.db:
                    cursor = self.db.execute(
                        "INSERT INTO proposals"
                        " (order_id, customer_email, amount_cents, currency, reason, created_at)"
                        " VALUES (?, ?, ?, ?, ?, ?)",
                        (order_id, customer_email, amount_cents, currency, reason, self._now().isoformat()),
                    )
            except sqlite3.IntegrityError as exc:
                raise DuplicateProposal(f"Order {order_id} already has an open refund proposal.") from exc
            return self._get(int(cursor.lastrowid or 0))

    def _get(self, seq: int) -> Proposal:
        row = self.db.execute("SELECT * FROM proposals WHERE seq = ?", (seq,)).fetchone()
        return _proposal(row)

    def get(self, proposal_id: str) -> Proposal | None:
        try:
            seq = _seq(proposal_id)
        except ValueError:
            return None
        with self._lock:
            row = self.db.execute("SELECT * FROM proposals WHERE seq = ?", (seq,)).fetchone()
        return _proposal(row) if row else None

    def list(self, status: Status | None = None) -> list[Proposal]:
        """All proposals, or those with one status, oldest first."""
        with self._lock:
            rows = self.db.execute(
                "SELECT * FROM proposals WHERE ?1 IS NULL OR status = ?1 ORDER BY seq", (status,)
            ).fetchall()
        return [_proposal(r) for r in rows]

    def decide(self, proposal_id: str, decision: Literal["approved", "rejected"], by: str) -> Proposal:
        """Record a person's decision. The same decision twice is a no-op; changing a decision is refused."""
        with self._lock, self.db:
            self.db.execute(
                "UPDATE proposals SET status = ?, decided_by = ? WHERE seq = ? AND status = 'pending'",
                (decision, by, _seq(proposal_id)),
            )
        proposal = self.get(proposal_id)
        if proposal is None:
            raise ProposalStateError(f"There is no proposal {proposal_id}.")
        settled = {"approved": ("approved", "issued"), "rejected": ("rejected",)}[decision]
        if proposal.status not in settled:
            raise ProposalStateError(f"Proposal {proposal_id} is already {proposal.status}.")
        return proposal

    def mark_issued(self, proposal_id: str, refund_id: str) -> None:
        with self._lock, self.db:
            self.db.execute(
                "UPDATE proposals SET status = 'issued', refund_id = ?"
                " WHERE seq = ? AND status IN ('approved', 'issued')",
                (refund_id, _seq(proposal_id)),
            )

    def close(self) -> None:
        self.db.close()


@dataclass
class ApprovalDesk:
    """What the approval screen does. Approve = record the decision, then issue the refund.

    `approve` may run twice for one proposal (a double click, two tabs, a retry after a timeout). It never
    short-circuits on "already issued": it always asks Helios with the same Idempotency-Key, so a refund
    whose answer was lost is confirmed rather than repeated, and the second call can never pay twice.
    """

    proposals: ProposalStore
    issue: Callable[[str], dict[str, Any]]  # tools.issue_refund bound to this store and a gateway

    def approve(self, proposal_id: str, by: str) -> dict[str, Any]:
        self.proposals.decide(proposal_id, "approved", by)
        return self.issue(proposal_id)

    def reject(self, proposal_id: str, by: str) -> Proposal:
        return self.proposals.decide(proposal_id, "rejected", by)
