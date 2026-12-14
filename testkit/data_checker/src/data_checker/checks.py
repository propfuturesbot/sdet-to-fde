"""The checks. Each is a small class with one method, `run(tables) -> CheckResult` (the strategy pattern): the
runner does not care which check it holds, so a new kind of check is a new class, not an edit to the runner.

Tables are `{name: list of row dicts}`; `to_rows` turns a pandas DataFrame into that shape, so every check
works on either. Each check makes one pass over its rows with a set or a Counter: O(n), or O(n + m) for
references.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

Row = Mapping[str, Any]
Tables = Mapping[str, list[Row]]
EXAMPLES = 5


def to_rows(data: Any) -> list[Row]:
    """A DataFrame or any iterable of dicts, as a list of dicts."""
    if hasattr(data, "to_dict"):
        return list(data.to_dict("records"))
    return list(data)


def is_null(value: Any) -> bool:
    """None, and the NaN pandas uses for a missing number (NaN is the only value not equal to itself)."""
    return value is None or (isinstance(value, float) and math.isnan(value))


@dataclass(frozen=True)
class CheckResult:
    check: str
    target: str
    passed: bool
    detail: str
    examples: list[Any] = field(default_factory=list)


class Check(Protocol):
    def run(self, tables: Tables) -> CheckResult: ...


def _result(check: str, target: str, bad: list[Any], ok_detail: str, bad_detail: str) -> CheckResult:
    if not bad:
        return CheckResult(check, target, True, ok_detail)
    return CheckResult(check, target, False, bad_detail.format(n=len(bad)), bad[:EXAMPLES])


@dataclass(frozen=True)
class RowCount:
    """A table that suddenly has no rows (a failed load) or ten times as many (a double load) is wrong even if
    every row looks fine."""

    table: str
    min: int
    max: int

    def run(self, tables: Tables) -> CheckResult:
        n = len(tables[self.table])
        ok = self.min <= n <= self.max
        return CheckResult("row count", self.table, ok, f"{n} rows (expected {self.min}..{self.max})")


@dataclass(frozen=True)
class Unique:
    """A key that repeats makes every join on it multiply rows, so totals double silently."""

    table: str
    columns: tuple[str, ...]

    def run(self, tables: Tables) -> CheckResult:
        seen = Counter(tuple(row[c] for c in self.columns) for row in tables[self.table])
        repeated = [key for key, n in seen.items() if n > 1]
        target = f"{self.table}({', '.join(self.columns)})"
        return _result("unique", target, repeated, "no repeated key", "{n} keys appear more than once")


@dataclass(frozen=True)
class NotNull:
    """NULL is "unknown": a NULL key joins to nothing and a NULL amount drops out of SUM without a word."""

    table: str
    column: str

    def run(self, tables: Tables) -> CheckResult:
        # The first column (usually the key) identifies a failing row without printing all of it.
        bad = [next(iter(row.values())) for row in tables[self.table] if is_null(row.get(self.column))]
        return _result("not null", f"{self.table}.{self.column}", bad, "no nulls", "{n} rows are null")


@dataclass(frozen=True)
class References:
    """Referential integrity: every child key exists in the parent. The parent keys go into a set first, so
    the check is O(n + m) rather than scanning the parent for every child (O(n * m)). Nulls are NotNull's
    job."""

    table: str
    column: str
    parent: str
    parent_column: str

    def run(self, tables: Tables) -> CheckResult:
        keys = {row[self.parent_column] for row in tables[self.parent]}
        values = (row[self.column] for row in tables[self.table])
        missing = sorted({v for v in values if not is_null(v) and v not in keys}, key=str)
        return _result(
            "references",
            f"{self.table}.{self.column} -> {self.parent}.{self.parent_column}",
            missing,
            "every key exists in the parent",
            "{n} keys point at nothing",
        )


@dataclass(frozen=True)
class InRange:
    table: str
    column: str
    min: float
    max: float

    def run(self, tables: Tables) -> CheckResult:
        values = (row[self.column] for row in tables[self.table])
        bad = [v for v in values if not is_null(v) and not self.min <= v <= self.max]
        return _result(
            "range",
            f"{self.table}.{self.column}",
            bad,
            f"all in {self.min}..{self.max}",
            "{n} values out of range",
        )


@dataclass(frozen=True)
class AllowedValues:
    table: str
    column: str
    allowed: frozenset[Any]

    def run(self, tables: Tables) -> CheckResult:
        values = (row[self.column] for row in tables[self.table])
        bad = sorted({v for v in values if not is_null(v) and v not in self.allowed}, key=str)
        return _result(
            "allowed values",
            f"{self.table}.{self.column}",
            bad,
            "only allowed values",
            "{n} values not allowed",
        )


# --- drift between runs ---------------------------------------------------------------------------

Snapshot = dict[str, dict[str, Any]]  # {table: {"rows": n, "columns": {column: {value: share}}}}


def snapshot(tables: Tables, columns: Mapping[str, Iterable[str]]) -> Snapshot:
    """What a run looked like: row counts, and the share of each value in the columns worth watching. Saved as
    JSON, it is the "yesterday" the next run compares against."""
    snap: Snapshot = {}
    for name, rows in tables.items():
        dists = {}
        for col in columns.get(name, []):
            counts = Counter(str(row.get(col)) for row in rows)
            dists[col] = {value: n / len(rows) for value, n in sorted(counts.items())}
        snap[name] = {"rows": len(rows), "columns": dists}
    return snap


def distribution_shift(before: Mapping[str, float], after: Mapping[str, float]) -> float:
    """Total variation distance: the share of rows that would have to change value to turn one distribution
    into the other. 0 = identical, 1 = nothing in common."""
    return sum(abs(before.get(v, 0.0) - after.get(v, 0.0)) for v in before.keys() | after.keys()) / 2


@dataclass(frozen=True)
class Drift:
    """Today's numbers against a saved snapshot of an earlier run. Each value can be valid on its own while
    the whole moved too much: a third fewer rows, or 'urgent' going from 5% to 40% of tickets."""

    table: str
    previous: Snapshot
    threshold: float

    def run(self, tables: Tables) -> CheckResult:
        before = self.previous.get(self.table)
        if before is None:
            return CheckResult("drift", self.table, True, "no earlier snapshot to compare with")
        now = snapshot({self.table: tables[self.table]}, {self.table: before["columns"]})[self.table]
        changes = {"rows": abs(now["rows"] - before["rows"]) / max(before["rows"], 1)}
        changes |= {c: distribution_shift(before["columns"][c], now["columns"][c]) for c in before["columns"]}
        moved = [f"{k} changed {v:.0%}" for k, v in changes.items() if v > self.threshold]
        return _result(
            "drift",
            self.table,
            moved,
            f"rows {before['rows']} -> {now['rows']}; nothing moved more than {self.threshold:.0%}",
            f"{{n}} measures moved more than {self.threshold:.0%}",
        )


def run_checks(checks: Iterable[Check], tables: Mapping[str, Any]) -> list[CheckResult]:
    """The runner: normalise the tables once, then ask every check, whatever its kind."""
    rows = {name: to_rows(data) for name, data in tables.items()}
    return [check.run(rows) for check in checks]
