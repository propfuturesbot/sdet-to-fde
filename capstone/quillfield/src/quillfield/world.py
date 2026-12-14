"""Quillfield Freight's world, built from a fixed seed: shippers, shipments, tracking events.

Same seed, same world, every run, and the world ends at a fixed moment (SEED_END), so ids and counts are
stable and the course can name them. The true journey of every shipment is generated first; the planted
data problems are applied afterwards, so the fixed world and the shipped one differ only where a problem
was planted.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from quillfield.planted import Planted

SEED = 20261201
SEED_END = datetime(2026, 12, 1, 18, 0, tzinfo=UTC)  # "now" in the Quillfield world
DAYS = 30
N_SHIPMENTS = 400
LB_PER_KG = 2.20462
HEAVY_SHIPPER = "shp_007"  # ships machine tools: the shipper whose weights arrive in pounds

TERMINALS: dict[str, tuple[str, str]] = {
    "CHI": ("Chicago", "America/Chicago"),
    "IND": ("Indianapolis", "America/Indiana/Indianapolis"),
    "MEM": ("Memphis", "America/Chicago"),
    "ATL": ("Atlanta", "America/New_York"),
    "DAL": ("Dallas", "America/Chicago"),
}
MOVE_CODES: dict[str, str] = {
    "PU": "Picked up",
    "DP": "Departed terminal",
    "AR": "Arrived at terminal",
    "OD": "Out for delivery",
    "DL": "Delivered",
}
EXCEPTION_CODES: dict[str, str] = {
    "WTH": "Weather delay",
    "DAM": "Freight damaged",
    "REF": "Refused by consignee",
    "ADR": "Address or access problem",
    "APT": "Missed delivery appointment",
    "MIS": "Misrouted to the wrong terminal",
}
SHIPPERS: dict[str, str] = {
    "shp_001": "Brightwater Ceramics",
    "shp_002": "Halvorsen Pump & Valve",
    "shp_003": "Copperleaf Home Goods",
    "shp_004": "Ostrander Paper Mills",
    "shp_005": "Bluefen Outdoor Supply",
    "shp_006": "Marrow Lane Bakeries",
    "shp_007": "Kestrel Machine Works",
    "shp_008": "Ambergate Pet Foods",
    "shp_009": "Tilbury Lighting",
    "shp_010": "Fernhollow Textiles",
    "shp_011": "Greyhaven Medical Supply",
    "shp_012": "Duskwood Furniture",
}
CONSIGNEES: tuple[str, ...] = (
    "Pinecrest Hardware",
    "Larkmoor Grocers",
    "Saltmarsh Building Supply",
    "Oakvale Hospital Stores",
    "Riverbend Garden Centre",
    "Northgate Office Interiors",
    "Hollis Street Market",
    "Cindergate Auto Parts",
    "Marigold Pet Stores",
    "Thornbury Furniture Outlet",
    "Westmere Appliance Depot",
    "Quarry Hill Home Store",
)


@dataclass(frozen=True)
class Shipment:
    pro: str
    shipper_id: str
    origin: str
    destination: str
    service: str  # standard | guaranteed
    pieces: int
    weight_kg: float
    consignee: str
    consignee_email: str
    booked_at: datetime
    promised_date: date  # in the destination terminal's local calendar


@dataclass(frozen=True)
class Event:
    id: int  # assigned in the order the TMS received events, not the order they happened
    pro: str
    code: str
    terminal: str
    occurred_at: datetime
    received_at: datetime
    note: str = ""


@dataclass
class World:
    shipments: dict[str, Shipment]
    events: list[Event]


def slug(name: str) -> str:
    return "".join(c for c in name.lower() if c.isalnum() or c == " ").replace(" ", "-")


def local_tz(terminal: str) -> ZoneInfo:
    return ZoneInfo(TERMINALS[terminal][1])


def add_business_days(start: date, days: int) -> date:
    day = start
    while days > 0:
        day += timedelta(days=1)
        if day.weekday() < 5:
            days -= 1
    return day


def at_local(day: date, hour: float, terminal: str) -> datetime:
    """A local wall-clock time at a terminal, as UTC."""
    local = datetime.combine(day, time()) + timedelta(hours=hour)
    return local.replace(tzinfo=local_tz(terminal)).astimezone(UTC)


def _shipment(rng: random.Random, number: int) -> Shipment:
    shipper = f"shp_{rng.randint(1, len(SHIPPERS)):03d}"
    origin, destination = rng.sample(list(TERMINALS), 2)
    booked_at = SEED_END - timedelta(days=DAYS) + timedelta(minutes=rng.randrange(DAYS * 24 * 60))
    pieces = rng.randint(1, 12)
    per_piece = rng.uniform(480, 950) if shipper == HEAVY_SHIPPER else rng.uniform(40, 600)
    consignee = rng.choice(CONSIGNEES)
    booked_local = booked_at.astimezone(local_tz(origin)).date()
    return Shipment(
        pro=f"QF{4100001 + number}",
        shipper_id=shipper,
        origin=origin,
        destination=destination,
        service="guaranteed" if rng.random() < 0.25 else "standard",
        pieces=pieces,
        weight_kg=round(per_piece * pieces, 1),
        consignee=consignee,
        consignee_email=f"receiving@{slug(consignee)}.example.com",
        booked_at=booked_at,
        promised_date=add_business_days(booked_local, rng.choice([1, 1, 2, 2, 3])),
    )


def _journey(rng: random.Random, s: Shipment) -> list[tuple[str, str, datetime, str]]:
    """Everything that really happened to one shipment: (code, terminal, when, note), in time order."""
    picked = s.booked_at + timedelta(hours=rng.uniform(2, 8))
    steps = [("PU", s.origin, picked, ""), ("DP", s.origin, picked + timedelta(hours=rng.uniform(1, 4)), "")]
    day = s.promised_date + timedelta(days=1 if rng.random() < 0.12 else 0)
    steps.append(("AR", s.destination, at_local(day, rng.uniform(3, 7), s.destination), ""))
    if rng.random() < 0.12:
        code = rng.choice(list(EXCEPTION_CODES))
        steps.append((code, s.destination, at_local(day, rng.uniform(8, 12), s.destination), ""))
        if code in {"REF", "DAM"}:
            return steps  # refused or damaged freight waits for the shipper's decision
        day = add_business_days(day, 1)
    steps.append(("OD", s.destination, at_local(day, rng.uniform(7, 9), s.destination), ""))
    steps.append(
        ("DL", s.destination, at_local(day, rng.uniform(10, 16), s.destination), "Signed by receiving")
    )
    return steps


def _events(rng: random.Random, shipments: list[Shipment]) -> list[Event]:
    """Events as the TMS received them. Some origin terminals upload departure scans in a late batch, so a
    scan can reach the TMS days after the delivery that followed it."""
    raw: list[Event] = []
    for s in shipments:
        late_batch = rng.random() < 0.08
        for code, terminal, occurred, note in _journey(rng, s):
            delay = timedelta(seconds=rng.randint(120, 1200))
            if late_batch and code == "DP":
                delay = timedelta(hours=rng.randint(36, 60))
            occurred = occurred.replace(microsecond=0)  # the TMS keeps whole seconds
            raw.append(Event(0, s.pro, code, terminal, occurred, occurred + delay, note))
    return [e for e in raw if e.occurred_at <= SEED_END and e.received_at <= SEED_END]


def _plant(rng: random.Random, world: World, planted: Planted) -> World:
    shipments, events = dict(world.shipments), list(world.events)
    if planted.weight_in_pounds:
        for pro, s in shipments.items():
            if s.shipper_id == HEAVY_SHIPPER:
                shipments[pro] = replace(s, weight_kg=round(s.weight_kg * LB_PER_KG, 1))
    if planted.terminal_local_time:
        events = [
            replace(e, occurred_at=e.occurred_at.astimezone(local_tz("MEM")).replace(tzinfo=UTC))
            if e.terminal == "MEM"
            else e
            for e in events
        ]
    if planted.duplicate_events:
        resent = [e for e in events if rng.random() < 0.04]
        events += [
            replace(e, received_at=e.received_at + timedelta(minutes=rng.randint(1, 30))) for e in resent
        ]
    return World(shipments, events)


def build(planted: Planted | None = None, seed: int = SEED) -> World:
    """The whole world. Event ids follow the order the TMS received the events."""
    rng = random.Random(seed)
    shipments = [_shipment(rng, n) for n in range(N_SHIPMENTS)]
    truth = World({s.pro: s for s in shipments}, _events(rng, shipments))
    world = _plant(random.Random(seed + 1), truth, planted or Planted())
    ordered = sorted(world.events, key=lambda e: (e.received_at, e.pro, e.code))
    world.events = [replace(e, id=n) for n, e in enumerate(ordered, start=1)]
    return world
