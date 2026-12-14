"""Pass/fail thresholds for a load test, checked on Locust's stats file (`locust --csv PREFIX` writes
PREFIX_stats.csv: one row per request name, plus an "Aggregated" row).

A threshold is one line a reviewer can read, e.g. `TTFT:p95<=1500` (the 95th percentile of time to first
token at most 1.5 s) or `Aggregated:failure_rate<=0.01`. Checking the numbers is separate from producing
them, so the threshold logic is tested on a recorded stats file in milliseconds, and a real load run only
has to write the file.

Locust rounds response times above 100 ms to two significant digits in its percentiles, so a threshold of
1500 ms compares against values like 1400 or 1500, never 1487.
"""

from __future__ import annotations

import csv
import operator
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

_PERCENTILE_COLUMNS = {"p50": "50%", "p90": "90%", "p95": "95%", "p99": "99%", "max": "100%"}
_OPS: dict[str, Callable[[float, float], bool]] = {"<=": operator.le, ">=": operator.ge}
_THRESHOLD = re.compile(r"^(?P<name>[^:]+?)\s*:\s*(?P<metric>\w+)\s*(?P<op><=|>=)\s*(?P<value>[\d.]+)$")


@dataclass(frozen=True)
class EndpointStats:
    name: str
    requests: int
    failures: int
    rps: float
    percentiles_ms: dict[str, float]

    @property
    def failure_rate(self) -> float:
        return self.failures / self.requests if self.requests else 0.0

    def metric(self, metric: str) -> float:
        if metric == "failure_rate":
            return self.failure_rate
        if metric == "rps":
            return self.rps
        if metric == "requests":
            return float(self.requests)
        if metric in self.percentiles_ms:
            return self.percentiles_ms[metric]
        raise ValueError(f"unknown metric {metric!r}")


@dataclass(frozen=True)
class Threshold:
    name: str
    metric: str
    op: str
    value: float

    @classmethod
    def parse(cls, text: str) -> Threshold:
        m = _THRESHOLD.match(text.strip())
        if not m:
            raise ValueError(f"not a threshold: {text!r} (write e.g. 'TTFT:p95<=1500')")
        return cls(m["name"], m["metric"], m["op"], float(m["value"]))

    def __str__(self) -> str:
        return f"{self.name}:{self.metric}{self.op}{self.value:g}"


def _number(value: str) -> float:
    return float(value) if value not in ("", "N/A") else 0.0


def read_stats(path: Path) -> dict[str, EndpointStats]:
    """Rows by request name ("TTFT", "/draft/stream", "Aggregated")."""
    stats: dict[str, EndpointStats] = {}
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            name = row["Name"]
            stats[name] = EndpointStats(
                name=name,
                requests=int(row["Request Count"]),
                failures=int(row["Failure Count"]),
                rps=_number(row["Requests/s"]),
                percentiles_ms={key: _number(row[col]) for key, col in _PERCENTILE_COLUMNS.items()},
            )
    return stats


def check(stats: dict[str, EndpointStats], thresholds: list[Threshold]) -> list[str]:
    """Every broken threshold, as a sentence. An empty list means the load test passed. A threshold on a
    request name that never ran is broken too: no data is not a pass."""
    violations: list[str] = []
    for t in thresholds:
        row = stats.get(t.name)
        if row is None or row.requests == 0:
            violations.append(f"{t}: no requests named {t.name!r} in the stats")
            continue
        actual = row.metric(t.metric)
        if not _OPS[t.op](actual, t.value):
            violations.append(f"{t}: measured {actual:g}")
    return violations
