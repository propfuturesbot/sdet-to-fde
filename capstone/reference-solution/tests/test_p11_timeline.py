"""The cleaned timeline: duplicates gone, clocks fixed, status from what happened last."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from exception_desk.probes import Snapshot
from exception_desk.timeline import Scan, clean, dedupe, fix_clocks, skewed_terminals, status
from quillfield.planted import Planted

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def scan(id: int, code: str, hours: float, terminal: str = "CHI", delay_min: float = 5) -> Scan:
    at = T0 + timedelta(hours=hours)
    return Scan(id, "QF4100001", code, terminal, at, at + timedelta(minutes=delay_min))


def row(s: Scan) -> dict[str, object]:
    iso = "%Y-%m-%dT%H:%M:%SZ"
    return {
        "id": s.id,
        "pro": s.pro,
        "code": s.code,
        "terminal": s.terminal,
        "occurred_at": s.occurred_at.strftime(iso),
        "received_at": s.received_at.strftime(iso),
    }


def test_a_resent_scan_is_dropped_and_the_first_copy_kept() -> None:
    first, resent = scan(1, "AR", 1), scan(7, "AR", 1, delay_min=25)
    assert dedupe([resent, scan(2, "OD", 2), first]) == [first, scan(2, "OD", 2)]


def test_status_comes_from_the_scan_that_happened_last_not_the_one_received_last() -> None:
    late_departure = scan(9, "DP", -20, delay_min=48 * 60)  # arrived in the TMS two days late
    timeline = clean([row(s) for s in (scan(1, "AR", 0), scan(2, "DL", 5), late_departure)], set())
    assert [s.code for s in timeline] == ["DP", "AR", "DL"] and status(timeline) == "delivered"
    assert status([]) == "booked"


def test_skew_is_judged_by_the_median_so_a_late_batch_is_not_skew() -> None:
    normal = [scan(n, "AR", n, "DAL") for n in range(10)] + [scan(99, "DP", 0, "DAL", delay_min=2 * 24 * 60)]
    local = [scan(100 + n, "AR", n, "MEM", delay_min=6 * 60 + 5) for n in range(5)]
    assert skewed_terminals(normal + local) == {"MEM"}


def test_a_local_wall_time_is_read_in_the_terminals_zone() -> None:
    labelled_utc = scan(1, "DL", 2, "MEM")  # 14:00 "UTC" that is really 14:00 in Memphis (UTC-6 in December)
    (fixed,) = fix_clocks([labelled_utc], {"MEM"})
    assert fixed.occurred_at - labelled_utc.occurred_at == timedelta(hours=6)
    assert fix_clocks([labelled_utc], set()) == [labelled_utc]


def test_the_cleaned_shipped_data_gives_the_fixed_systems_status_for_every_shipment(
    snapshot_of: Callable[[Planted], Snapshot],
) -> None:
    """The whole point: from the broken data as shipped, recover what the fixed TMS would say."""
    shipped, fixed = snapshot_of(Planted()), snapshot_of(Planted.none())
    by_pro: dict[str, list[dict[str, object]]] = {}
    for e in shipped.events:
        by_pro.setdefault(str(e["pro"]), []).append(e)
    local_clock = skewed_terminals(clean(shipped.events, set()))
    ours = {s["pro"]: status(clean(by_pro.get(s["pro"], []), local_clock)) for s in shipped.shipments}
    assert local_clock == {"MEM"}
    assert ours == {s["pro"]: s["status"] for s in fixed.shipments}
