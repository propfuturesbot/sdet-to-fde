"""The declarative check spec: plain data (a Python dict, or the same thing as JSON), so the people who know
the data can read and change the rules without reading the checks' code.

    {
      "tables": {
        "daily_ticket_usage": {
          "rows": [1, 100000],                         # expected row count range
          "unique": [["customer_id", "day"]],          # keys (one or more columns)
          "not_null": ["customer_id", "day"],
          "references": {"customer_id": "customers.id"},
          "range": {"tickets": [1, 500]},
          "allowed": {"status": ["open", "closed"]}
        }
      },
      "drift": {"threshold": 0.1, "columns": {"tickets": ["status"]}}
    }
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from data_checker.checks import (
    AllowedValues,
    Check,
    Drift,
    InRange,
    NotNull,
    References,
    RowCount,
    Snapshot,
    Unique,
)

Spec = dict[str, Any]


def load_spec(path: Path) -> Spec:
    return json.loads(path.read_text())


def checks_from_spec(spec: Spec, previous: Snapshot | None = None) -> list[Check]:
    """Turn the spec into Check objects. Drift checks are added only when an earlier snapshot is given."""
    checks: list[Check] = []
    for table, rules in spec["tables"].items():
        if "rows" in rules:
            checks.append(RowCount(table, *rules["rows"]))
        checks += [Unique(table, tuple(cols)) for cols in rules.get("unique", [])]
        checks += [NotNull(table, col) for col in rules.get("not_null", [])]
        for col, target in rules.get("references", {}).items():
            parent, parent_col = target.split(".")
            checks.append(References(table, col, parent, parent_col))
        checks += [InRange(table, col, lo, hi) for col, (lo, hi) in rules.get("range", {}).items()]
        checks += [AllowedValues(table, col, frozenset(v)) for col, v in rules.get("allowed", {}).items()]
    if previous is not None:
        threshold = spec.get("drift", {}).get("threshold", 0.1)
        checks += [Drift(table, previous, threshold) for table in spec["tables"]]
    return checks


def drift_columns(spec: Spec) -> dict[str, list[str]]:
    return spec.get("drift", {}).get("columns", {})
