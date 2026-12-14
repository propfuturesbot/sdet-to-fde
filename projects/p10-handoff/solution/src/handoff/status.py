"""The weekly status update: done, at risk, what we need, built from a small YAML file of work items.

The rules are the point. "Done" needs evidence (a number, a test, a link), or it is a claim. "At risk" needs
the risk and the plan, or it is a worry. "What we need" names who and by when, or nobody acts on it. Every
item is checked and every problem reported at once, so the writer fixes the file in one pass.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

import yaml

State = Literal["done", "at_risk", "need"]
REQUIRED: dict[State, tuple[str, ...]] = {
    "done": ("evidence",),
    "at_risk": ("risk", "plan"),
    "need": ("owner", "by"),
}
HEADINGS: dict[State, str] = {"done": "Done", "at_risk": "At risk", "need": "What we need"}


@dataclass(frozen=True)
class Item:
    title: str
    state: State
    evidence: str = ""
    risk: str = ""
    plan: str = ""
    owner: str = ""  # who we need it from
    by: dt.date | None = None


@dataclass(frozen=True)
class StatusUpdate:
    project: str
    week: str
    items: tuple[Item, ...]


class StatusError(ValueError):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def parse(body: dict[str, Any]) -> StatusUpdate:
    problems: list[str] = []
    items: list[Item] = []
    for n, raw in enumerate(body.get("items") or [], start=1):
        title = str(raw.get("title", "")).strip() or f"item {n}"
        state = raw.get("state")
        if state not in REQUIRED:
            problems.append(f"{title}: state must be one of {', '.join(REQUIRED)}, not {state!r}")
            continue
        missing = [field for field in REQUIRED[state] if not raw.get(field)]
        if missing:
            problems.append(f"{title}: '{state}' needs {' and '.join(missing)}")
            continue
        by = raw.get("by")
        if by is not None and not isinstance(by, dt.date):
            problems.append(f"{title}: 'by' must be a date like 2026-12-18, not {by!r}")
            continue
        fields = {k: str(raw[k]).strip() for k in ("evidence", "risk", "plan", "owner") if raw.get(k)}
        items.append(Item(title=title, state=cast(State, state), by=by, **fields))
    for key in ("project", "week"):
        if not body.get(key):
            problems.append(f"the file needs '{key}'")
    if problems:
        raise StatusError(problems)
    return StatusUpdate(str(body["project"]), str(body["week"]), tuple(items))


def load(path: Path) -> StatusUpdate:
    return parse(yaml.safe_load(path.read_text(encoding="utf-8")) or {})


def _line(item: Item) -> str:
    match item.state:
        case "done":
            return f"- **{item.title}.** {item.evidence}"
        case "at_risk":
            return f"- **{item.title}.** {item.risk} Plan: {item.plan}"
        case "need":
            when = item.by.strftime("%a %d %b").replace(" 0", " ") if item.by else ""
            return f"- **{item.title}**, from {item.owner}, by {when}."


def render(update: StatusUpdate) -> str:
    """Three sections, always all three: an empty one says "Nothing this week." so the reader knows nothing
    was left out. Requests are sorted by date (soonest first); the rest keep the writer's order."""
    groups: dict[State, list[Item]] = {state: [] for state in HEADINGS}
    for item in update.items:
        groups[item.state].append(item)
    groups["need"].sort(key=lambda i: i.by or dt.date.max)  # O(k log k) on the few requests
    out = [f"# {update.project}: status, {update.week}", ""]
    for state, heading in HEADINGS.items():
        out += [f"## {heading}", ""]
        out += [_line(i) for i in groups[state]] or ["Nothing this week."]
        out.append("")
    return "\n".join(out)
