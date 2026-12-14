"""Tracking events as they really happened: duplicates removed, terminal clocks corrected, status by time.

The TMS stores scans as the EDI feed delivers them: some twice, some days late, and one terminal's in local
time labelled UTC. Everything that decides what to tell a customer reads the cleaned timeline, never the
TMS's own `status`.
"""

from __future__ import annotations

import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

STATUS_BY_CODE = {
    "PU": "in_transit",
    "DP": "in_transit",
    "AR": "in_transit",
    "OD": "out_for_delivery",
    "DL": "delivered",
    **dict.fromkeys(("WTH", "DAM", "REF", "ADR", "APT", "MIS"), "exception"),
}
TERMINAL_ZONES = {
    "CHI": "America/Chicago",
    "IND": "America/Indiana/Indianapolis",
    "MEM": "America/Chicago",
    "ATL": "America/New_York",
    "DAL": "America/Chicago",
}
SKEW_THRESHOLD = timedelta(hours=1)  # a scan normally reaches the TMS within minutes


@dataclass(frozen=True)
class Scan:
    id: int
    pro: str
    code: str
    terminal: str
    occurred_at: datetime
    received_at: datetime

    @property
    def key(self) -> tuple[str, str, str, datetime]:
        """What makes two scans the same scan: a resent scan has a new id but the same key."""
        return (self.pro, self.code, self.terminal, self.occurred_at)


def parse_time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)


def parse(rows: Iterable[Mapping[str, Any]]) -> list[Scan]:
    return [
        Scan(
            r["id"],
            r["pro"],
            r["code"],
            r["terminal"],
            parse_time(r["occurred_at"]),
            parse_time(r["received_at"]),
        )
        for r in rows
    ]


def dedupe(scans: Iterable[Scan]) -> list[Scan]:
    """Keep the first copy of each scan. One pass with a set: O(n), against O(n^2) comparing every pair."""
    seen: set[tuple[str, str, str, datetime]] = set()
    kept = []
    for scan in sorted(scans, key=lambda s: s.id):
        if scan.key not in seen:
            seen.add(scan.key)
            kept.append(scan)
    return kept


def skewed_terminals(scans: Iterable[Scan]) -> set[str]:
    """Terminals whose median delay from scan to TMS is over an hour: their clock is not UTC. The median, not
    the mean, so a terminal's late batch uploads (days late, a few percent of scans) do not count as skew."""
    delays: dict[str, list[float]] = {}
    for s in scans:
        delays.setdefault(s.terminal, []).append((s.received_at - s.occurred_at).total_seconds())
    limit = SKEW_THRESHOLD.total_seconds()
    return {terminal for terminal, d in delays.items() if statistics.median(d) > limit}


def fix_clocks(scans: Iterable[Scan], local_clock: set[str]) -> list[Scan]:
    """Read the wall time of scans from `local_clock` terminals as the terminal's local time."""
    return [
        replace(
            s, occurred_at=s.occurred_at.replace(tzinfo=ZoneInfo(TERMINAL_ZONES[s.terminal])).astimezone(UTC)
        )
        if s.terminal in local_clock
        else s
        for s in scans
    ]


def clean(rows: Iterable[Mapping[str, Any]], local_clock: set[str]) -> list[Scan]:
    """One shipment's (or all) events: deduplicated, clocks fixed, in the order they happened."""
    return sorted(fix_clocks(dedupe(parse(rows)), local_clock), key=lambda s: (s.occurred_at, s.id))


def status(timeline: Sequence[Scan]) -> str:
    """Status from the scan that happened last, not the one the TMS received last."""
    return STATUS_BY_CODE[timeline[-1].code] if timeline else "booked"
