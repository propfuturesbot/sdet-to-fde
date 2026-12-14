"""Then the tool: the same spec, checked by pandera (MIT) instead of our own classes.

Having written the checks by hand first, you can read what pandera does for you: a schema per table, every
failure collected in one DataFrame (`lazy=True`), the check named in each failure. What it does not do out of
the box: references across tables (we pass the parent's keys in as an `isin` list) and drift between runs
(that needs a saved snapshot, which is why `checks.Drift` stays ours).
"""

from __future__ import annotations

from collections.abc import Mapping

import pandas as pd
import pandera.pandas as pa

from data_checker.spec import Spec


def schemas_from_spec(spec: Spec, frames: Mapping[str, pd.DataFrame]) -> dict[str, pa.DataFrameSchema]:
    schemas = {}
    for table, rules in spec["tables"].items():
        columns: dict[str, list[pa.Check]] = {}
        for col, target in rules.get("references", {}).items():
            parent, parent_col = target.split(".")
            parent_keys = frames[parent][parent_col].dropna().unique().tolist()
            columns.setdefault(col, []).append(pa.Check.isin(parent_keys, error=f"references {target}"))
        for col, (lo, hi) in rules.get("range", {}).items():
            columns.setdefault(col, []).append(pa.Check.in_range(lo, hi))
        for col, allowed in rules.get("allowed", {}).items():
            columns.setdefault(col, []).append(pa.Check.isin(allowed))
        not_null = set(rules.get("not_null", []))
        frame_checks = []
        if "rows" in rules:
            lo, hi = rules["rows"]
            frame_checks.append(
                pa.Check(lambda df, lo=lo, hi=hi: lo <= len(df) <= hi, name=f"rows {lo}..{hi}")
            )
        schemas[table] = pa.DataFrameSchema(
            {
                col: pa.Column(checks=columns.get(col, []), nullable=col not in not_null)
                for col in sorted(columns.keys() | not_null)
            },
            checks=frame_checks,
            # pandera takes one (multi-column) key per schema; our specs have one key per table.
            unique=rules["unique"][0] if rules.get("unique") else None,
        )
    return schemas


def pandera_failures(spec: Spec, frames: Mapping[str, pd.DataFrame]) -> pd.DataFrame:
    """Every failure of every table, one row each: table, column, check, failing value."""
    found = []
    for table, schema in schemas_from_spec(spec, frames).items():
        try:
            schema.validate(frames[table], lazy=True)
        except pa.errors.SchemaErrors as err:
            cases = err.failure_cases[["column", "check", "failure_case"]].assign(table=table)
            found.append(cases[["table", "column", "check", "failure_case"]])
    columns = ["table", "column", "check", "failure_case"]
    return pd.concat(found, ignore_index=True) if found else pd.DataFrame(columns=columns)
