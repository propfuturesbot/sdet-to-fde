"""Every planted problem has a probe that finds it, and every probe stays quiet once the problem is fixed.

Each probe runs twice: on a system with only its own problem planted (it must report) and on the fixed
system (it must not). The first proves it detects the problem without help from the others; the second
proves it is not a probe that always says "found".
"""

from __future__ import annotations

import csv
from collections.abc import Callable

import pytest
from exception_desk import probes
from exception_desk.desk import CUSTOMER_CONTACT
from exception_desk.probes import Finding, Snapshot
from exception_desk.tms import TmsClient
from p11_support import BINDER, KEY, SPARE_KEY, System
from quillfield.planted import PLANTED_NAMES, Planted

Probe = Callable[[System, Callable[[Planted], Snapshot], Planted], Finding | None]

PROBES: dict[str, Probe] = {
    "page_cap": lambda system, snap, p: probes.page_cap(system[0], KEY),
    "retry_after_ms": lambda system, snap, p: probes.retry_after_units(system[0], SPARE_KEY),
    "idempotency_ignores_body": lambda system, snap, p: probes.idempotency_body(system[0], KEY, "QF4100052"),
    "status_by_event_id": lambda system, snap, p: probes.status_order(snap(p)),
    "terminal_local_time": lambda system, snap, p: probes.clock_skew(snap(p)),
    "duplicate_events": lambda system, snap, p: probes.duplicate_events(snap(p)),
    "weight_in_pounds": lambda system, snap, p: probes.weight_units(snap(p)),
}


def test_every_planted_problem_has_a_probe() -> None:
    assert set(PROBES) == set(PLANTED_NAMES)


@pytest.mark.parametrize("name", [pytest.param(n, marks=pytest.mark.planted(n)) for n in PLANTED_NAMES])
def test_the_probe_finds_its_problem_alone_and_is_quiet_when_fixed(
    name: str, make_system: Callable[[Planted], System], snapshot_of: Callable[[Planted], Snapshot]
) -> None:
    planted, fixed = Planted.only(name), Planted.none()
    finding = PROBES[name](make_system(planted), snapshot_of, planted)
    assert finding is not None and finding.problem == name
    assert PROBES[name](make_system(fixed), snapshot_of, fixed) is None


def test_on_the_shipped_system_every_probe_reports(
    shipped: System, snapshot_of: Callable[[Planted], Snapshot]
) -> None:
    found = {name: probe(shipped, snapshot_of, Planted()) for name, probe in PROBES.items()}
    detail = {name: f"{f.detail} {f.examples}" for name, f in found.items() if f is not None}
    assert detail.keys() == found.keys()
    assert detail["page_cap"].startswith("asked for 100, got 50 of 400")
    assert "('MEM',)" in detail["terminal_local_time"]
    assert "shippers: shp_007" in detail["weight_in_pounds"]
    assert "91 keys" in detail["duplicate_events"]
    assert "10 shipments" in detail["status_by_event_id"]


@pytest.mark.planted("binder_codes")
def test_the_operations_binder_uses_codes_the_tms_rejects(shipped: System) -> None:
    finding = probes.binder_codes(BINDER, TmsClient(shipped[0], KEY).exception_codes())
    assert finding is not None and finding.examples == ("DMG", "SHT", "WX")


def test_the_desks_contact_rule_is_the_binders_under_the_tms_codes() -> None:
    renamed = {"WX": "WTH", "DMG": "DAM"}
    with BINDER.open(newline="") as f:
        rows = list(csv.DictReader(f))
    binder = {renamed.get(r["code"], r["code"]): r["customer_contact"] == "yes" for r in rows}
    assert {code: contact for code, contact in binder.items() if code != "SHT"} == CUSTOMER_CONTACT  # retired


def test_the_data_probes_read_the_right_tables(snapshot_of: Callable[[Planted], Snapshot]) -> None:
    """A check that must pass: every event belongs to a known shipment."""
    assert probes.orphan_events(snapshot_of(Planted())) is None
