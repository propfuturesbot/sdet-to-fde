"""run_sync: pull every ticket changed since the last successful run and upsert it.

Incremental by a watermark: the newest `updated_at` we have stored, kept in the sync-state table. Helios
filters with `updated_at >= since` (inclusive), so the ticket on the boundary is read again on the next run;
the upsert makes that harmless, and inclusive is the safe side (a ticket updated in the same second as the
watermark is never missed). The watermark comes from Helios's own timestamps, not our clock, so clock skew
between the two machines cannot open a gap.

The watermark only moves after the whole run succeeded. A run that fails halfway keeps the pages it already
wrote and the next run starts from the old watermark again; upserts make the repeated pages a no-op.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime

from ticket_sync.client import HelpdeskClient
from ticket_sync.models import iso
from ticket_sync.store import Outcome, TicketRepository

log = logging.getLogger(__name__)

WATERMARK = "tickets.updated_since"


@dataclass(frozen=True)
class SyncResult:
    fetched: int
    inserted: int
    updated: int
    unchanged: int
    stale: int
    since: str | None
    watermark: str | None

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


async def run_sync(client: HelpdeskClient, store: TicketRepository, *, full: bool = False) -> SyncResult:
    since = None if full else store.get_state(WATERMARK)
    outcomes: Counter[Outcome] = Counter()
    newest = since
    async for page in client.iter_pages(updated_since=datetime.fromisoformat(since) if since else None):
        outcomes.update(store.upsert_many(page))
        if page:  # pages come ordered by updated_at, so the last ticket is the newest
            newest = max(newest or "", iso(page[-1].updated_at))
    if newest:
        store.set_state(WATERMARK, newest)
    result = SyncResult(
        fetched=outcomes.total(),
        inserted=outcomes["inserted"],
        updated=outcomes["updated"],
        unchanged=outcomes["unchanged"],
        stale=outcomes["stale"],
        since=since,
        watermark=newest,
    )
    log.info("sync done: %s", result)
    return result
