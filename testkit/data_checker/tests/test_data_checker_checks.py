"""One test per check type, on lists of dicts and on DataFrames."""

from __future__ import annotations

import pandas as pd
from data_checker import AllowedValues, InRange, NotNull, References, RowCount, Unique, run_checks

CUSTOMERS = [
    {"id": "cus_1", "name": "Aurora", "account": "acc_1"},
    {"id": "cus_2", "name": "Bluebird", "account": None},
]
USAGE = [
    {"customer_id": "cus_1", "day": "2026-11-03", "tickets": 2, "status": "billed"},
    {"customer_id": "cus_1", "day": "2026-11-03", "tickets": 1, "status": "billed"},
    {"customer_id": "cus_9", "day": "2026-11-04", "tickets": -1, "status": "lost"},
]
TABLES = {"customers": CUSTOMERS, "usage": USAGE}


def one(check, tables=TABLES):
    return run_checks([check], tables)[0]


def test_row_count():
    assert one(RowCount("usage", 1, 10)).passed
    failed = one(RowCount("usage", 5, 10))
    assert not failed.passed
    assert failed.detail == "3 rows (expected 5..10)"


def test_unique_single_and_composite_keys():
    assert one(Unique("customers", ("id",))).passed
    failed = one(Unique("usage", ("customer_id", "day")))
    assert (failed.passed, failed.examples) == (False, [("cus_1", "2026-11-03")])


def test_not_null():
    assert one(NotNull("customers", "name")).passed
    failed = one(NotNull("customers", "account"))
    assert (failed.passed, failed.detail) == (False, "1 rows are null")


def test_references():
    failed = one(References("usage", "customer_id", "customers", "id"))
    assert (failed.passed, failed.examples) == (False, ["cus_9"])


def test_references_ignore_nulls():
    tables = {"child": [{"parent_id": None}], "parent": [{"id": 1}]}
    assert one(References("child", "parent_id", "parent", "id"), tables).passed


def test_range():
    failed = one(InRange("usage", "tickets", 0, 100))
    assert (failed.passed, failed.examples) == (False, [-1])


def test_allowed_values():
    failed = one(AllowedValues("usage", "status", frozenset({"billed", "credited"})))
    assert (failed.passed, failed.examples) == (False, ["lost"])


def test_dataframes_work_too_and_nan_is_null():
    frame = pd.DataFrame({"id": [1, 2, 3], "score": [0.5, float("nan"), 0.9]})
    results = run_checks(
        [Unique("t", ("id",)), NotNull("t", "score"), InRange("t", "score", 0, 1)], {"t": frame}
    )
    assert [r.passed for r in results] == [True, False, True]
