"""Settings from the environment (prefix TICKET_SYNC_), so credentials never live in the code or in Git."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    helios_url: str
    client_id: str
    client_secret: str
    db_path: str
    webhook_secret: str | None
    page_size: int

    @classmethod
    def from_env(cls) -> Config:
        secret = os.environ.get("TICKET_SYNC_CLIENT_SECRET")
        if not secret:
            raise SystemExit("Set TICKET_SYNC_CLIENT_SECRET (see projects/p03-ticket-sync/README.md)")
        return cls(
            helios_url=os.environ.get("TICKET_SYNC_HELIOS_URL", "http://localhost:8000"),
            client_id=os.environ.get("TICKET_SYNC_CLIENT_ID", "helios-demo-client"),
            client_secret=secret,
            db_path=os.environ.get("TICKET_SYNC_DB", "tickets.db"),
            webhook_secret=os.environ.get("TICKET_SYNC_WEBHOOK_SECRET") or None,
            page_size=int(os.environ.get("TICKET_SYNC_PAGE_SIZE", "100")),
        )
