"""In-memory state of the API: credentials, tokens, rate-limit windows, webhook plumbing.

One `ApiState` lives on `app.state.api`. Tests replace `clock`, `webhook_transport` and `retry_backoff`
to make time and delivery deterministic without touching the network.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

# helios/src/helios/api/state.py -> helios/credentials.example.json
CREDENTIALS_FILE = Path(__file__).resolve().parents[3] / "credentials.example.json"

# Used only when the example file is not shipped (e.g. a slim container image). Same fake values.
DEFAULT_CLIENTS = {
    "helios-demo-client": "demo-secret-not-real-0001",
    "helios-second-client": "demo-secret-not-real-0002",
}


def load_clients(path: Path | None = None) -> dict[str, str]:
    """client_id -> client_secret, from HELIOS_CREDENTIALS_FILE or helios/credentials.example.json."""
    path = path or Path(os.environ.get("HELIOS_CREDENTIALS_FILE", CREDENTIALS_FILE))
    if not path.exists():
        return dict(DEFAULT_CLIENTS)
    data = json.loads(path.read_text())
    return {c["client_id"]: c["client_secret"] for c in data.get("clients", [])}


@dataclass
class Token:
    client_id: str
    expires_at: float


@dataclass
class RateWindow:
    start: float
    count: int = 0


@dataclass
class ApiState:
    clients: dict[str, str] = field(default_factory=load_clients)
    clock: Callable[[], float] = time.time
    tokens: dict[str, Token] = field(default_factory=dict)
    rate_windows: dict[str, RateWindow] = field(default_factory=dict)
    request_count: int = 0
    # Webhooks: None means a real network transport; tests pass an httpx.MockTransport.
    webhook_transport: httpx.AsyncBaseTransport | None = None
    webhook_timeout: float = 5.0
    retry_backoff: float = 0.5
    max_retries: int = 3
    held_events: list[dict[str, Any]] = field(default_factory=list)

    def now(self) -> datetime:
        """Current UTC time, naive (as stored in SQLite), to the second."""
        return datetime.fromtimestamp(int(self.clock()), UTC).replace(tzinfo=None)


def iso(dt: datetime) -> str:
    """UTC datetime (naive or aware) -> '2026-12-01T18:00:00Z'."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(UTC).replace(tzinfo=None)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(text: str) -> datetime:
    """ISO 8601 (with Z or an offset; naive means UTC) -> naive UTC datetime. Raises ValueError."""
    text = text.strip()
    # An unencoded "+00:00" in a query string arrives as " 00:00".
    if "T" in text and text.count(" ") == 1:
        text = text.replace(" ", "+")
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is not None:
        dt = dt.astimezone(UTC).replace(tzinfo=None)
    return dt
