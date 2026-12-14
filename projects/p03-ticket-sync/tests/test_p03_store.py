"""TicketStore: upsert by id keeps one row per ticket and the newer version of it."""

from __future__ import annotations

from pathlib import Path

import pytest
from mock_helpdesk import make_tickets
from ticket_sync.models import parse_ticket
from ticket_sync.store import TicketStore

T1, T2, T3 = (parse_ticket(t) for t in make_tickets(3))


def duplicate_rows(store: TicketStore) -> int:
    return int(store.db.execute("SELECT COUNT(*) - COUNT(DISTINCT id) FROM tickets").fetchone()[0])


@pytest.mark.catches("retry-duplicates")
def test_p03_writing_a_ticket_twice_keeps_one_row(store: TicketStore) -> None:
    assert store.upsert(T1) == "inserted"
    assert store.upsert(T1) == "unchanged"
    assert duplicate_rows(store) == 0 and store.count() == 1


@pytest.mark.catches("retry-duplicates")
def test_p03_the_newer_version_wins_whatever_the_order(store: TicketStore) -> None:
    newer = T1.model_copy(update={"status": "solved", "updated_at": T2.updated_at})
    assert store.upsert(newer) == "inserted"
    assert store.upsert(T1) == "stale"
    assert store.count() == 1
    stored = store.get(T1.id)
    assert stored is not None and stored.status == "solved"


def test_p03_list_filters_and_orders_newest_first(store: TicketStore) -> None:
    store.upsert_many([T1, T2, T3])
    assert [t.id for t in store.list_tickets()] == [T3.id, T2.id, T1.id]
    assert [t.id for t in store.list_tickets(status=T2.status)] == [T2.id]
    assert [t.id for t in store.list_tickets(account_id=T1.account_id)] == [T1.id]
    assert [t.id for t in store.list_tickets(limit=1, offset=1)] == [T2.id]
    assert store.get(99999) is None


def test_p03_state_and_tickets_survive_a_restart(tmp_path: Path) -> None:
    first = TicketStore(tmp_path / "tickets.db")
    first.upsert(T1)
    first.set_state("tickets.updated_since", "2026-11-01T00:00:00Z")
    first.set_state("tickets.updated_since", "2026-11-02T00:00:00Z")
    first.close()
    second = TicketStore(tmp_path / "tickets.db")
    assert second.get_state("tickets.updated_since") == "2026-11-02T00:00:00Z"
    assert second.get(T1.id) == T1
    second.close()
