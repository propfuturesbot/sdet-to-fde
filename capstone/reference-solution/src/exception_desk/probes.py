"""Probes: small, repeatable checks that find each problem in the customer's system and data.

Each probe answers "is this problem here?" with a Finding (what, how much, a few examples) or None. The
harness runs every probe against the system as shipped (each must report) and against the fixed system
(each must stay quiet): a probe that cannot stay quiet is not evidence of anything. Data probes reuse the
data checker's checks (testkit tool #4); API probes call the HTTP API directly, because they test the
contract, not our client.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
from data_checker import CheckResult, InRange, References, Unique, run_checks

from exception_desk.timeline import clean, parse, skewed_terminals, status
from exception_desk.tms import WINDOW_SECONDS, TmsClient

MAX_KG_PER_PIECE = 1000  # service guide, "Weights and dimensions"


@dataclass(frozen=True)
class Finding:
    problem: str
    detail: str
    examples: tuple[Any, ...] = ()


@dataclass(frozen=True)
class Snapshot:
    """Every shipment and every raw event, as the API serves them: what the data probes read."""

    shipments: list[dict[str, Any]]
    events: list[dict[str, Any]]


def take_snapshot(tms: TmsClient) -> Snapshot:
    """One request per page, then one per shipment (the API has no bulk events endpoint): about 405
    requests, so about 7 minutes at 60 a minute. The client's retries absorb the 429s."""
    shipments = list(tms.shipments())
    return Snapshot(shipments, [e for s in shipments for e in tms.events(s["pro"])])


def _finding(problem: str, result: CheckResult) -> Finding | None:
    return (
        None
        if result.passed
        else Finding(problem, f"{result.target}: {result.detail}", tuple(result.examples))
    )


# ---------------------------------------------------------------- API contract


def page_cap(http: httpx.Client, api_key: str) -> Finding | None:
    """Ask for 100 per page (the documented maximum) and count what comes back."""
    body = http.get("/api/v1/shipments", params={"per_page": 100}, headers={"X-Api-Key": api_key}).json()
    served, total = len(body["shipments"]), body["total"]
    if served < min(100, total):
        detail = f"asked for 100, got {served} of {total}; response says per_page={body['per_page']}"
        return Finding("page_cap", detail + f", total_pages={body['total_pages']}")
    return None


def retry_after_units(http: httpx.Client, api_key: str) -> Finding | None:
    """Spend a key's whole window, then read the 429's Retry-After. Use a key nothing else is using."""
    headers = {"X-Api-Key": api_key}
    for _ in range(200):
        response = http.get("/api/v1/exception-codes", headers=headers)
        if response.status_code == 429:
            value = int(response.headers["retry-after"])
            if value > WINDOW_SECONDS:
                return Finding("retry_after_ms", f"Retry-After: {value} for a {WINDOW_SECONDS} s window")
            return None
    return Finding("retry_after_ms", "no 429 after 200 requests: the documented rate limit is not enforced")


def idempotency_body(http: httpx.Client, api_key: str, pro: str) -> Finding | None:
    """Reuse one Idempotency-Key with two different bodies. The second must be refused (409), not
    answered with the first exception as if it were the second. Writes one exception: use a test system."""
    headers = {"X-Api-Key": api_key, "Idempotency-Key": f"probe:{pro}"}
    url = f"/api/v1/shipments/{pro}/exceptions"
    first = http.post(url, json={"code": "WTH", "note": "probe", "reported_by": "probe"}, headers=headers)
    second = http.post(url, json={"code": "DAM", "note": "probe", "reported_by": "probe"}, headers=headers)
    if first.status_code == 201 and second.status_code < 300:
        detail = (
            f"second body (DAM) answered {second.status_code} with the first event ({second.json()['code']})"
        )
        return Finding("idempotency_ignores_body", detail)
    return None


# ---------------------------------------------------------------- data


def status_order(snap: Snapshot) -> Finding | None:
    """The TMS's status against the status of the scan that happened last (deduplicated, clocks fixed)."""
    local_clock = skewed_terminals(parse(snap.events))
    by_pro: dict[str, list[dict[str, Any]]] = {}
    for e in snap.events:
        by_pro.setdefault(e["pro"], []).append(e)
    wrong = [
        (s["pro"], s["status"], truth)
        for s in snap.shipments
        if (truth := status(clean(by_pro.get(s["pro"], []), local_clock))) != s["status"]
    ]
    if wrong:
        return Finding("status_by_event_id", f"{len(wrong)} shipments show the wrong status", tuple(wrong))
    return None


def clock_skew(snap: Snapshot) -> Finding | None:
    skewed = sorted(skewed_terminals(parse(snap.events)))
    if skewed:
        return Finding("terminal_local_time", "median scan-to-TMS delay over an hour", tuple(skewed))
    return None


def duplicate_events(snap: Snapshot) -> Finding | None:
    check = Unique("events", ("pro", "code", "terminal", "occurred_at"))
    return _finding("duplicate_events", run_checks([check], {"events": snap.events})[0])


def weight_units(snap: Snapshot) -> Finding | None:
    """kg per piece above the service guide's 1,000 kg maximum: almost always pounds typed as kilograms."""
    rows = [
        {"shipper": s["shipper_id"], "kg_per_piece": s["weight_kg"] / s["pieces"]} for s in snap.shipments
    ]
    result = run_checks([InRange("rows", "kg_per_piece", 1, MAX_KG_PER_PIECE)], {"rows": rows})[0]
    if result.passed:
        return None
    shippers = sorted({r["shipper"] for r in rows if r["kg_per_piece"] > MAX_KG_PER_PIECE})
    return Finding(
        "weight_in_pounds", f"{result.detail}; shippers: {', '.join(shippers)}", tuple(result.examples)
    )


def orphan_events(snap: Snapshot) -> Finding | None:
    """Every event belongs to a shipment we know: a sanity check that should pass, so the data probes are
    known to be reading the right tables."""
    tables = {"events": snap.events, "shipments": snap.shipments}
    return _finding("orphan_events", run_checks([References("events", "pro", "shipments", "pro")], tables)[0])


# ---------------------------------------------------------------- documents


def binder_codes(binder: Path, tms_codes: set[str]) -> Finding | None:
    """Codes in the operations binder that the TMS does not accept."""
    with binder.open(newline="") as f:
        unknown = sorted(row["code"] for row in csv.DictReader(f) if row["code"] not in tms_codes)
    if unknown:
        return Finding("binder_codes", "binder codes the TMS rejects", tuple(unknown))
    return None
