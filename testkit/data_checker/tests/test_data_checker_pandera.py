"""Then the tool: pandera, given the same spec, flags the same problems as our hand-written checks."""

from __future__ import annotations

import pandas as pd
from data_checker import checks_from_spec, run_checks
from data_checker.with_pandera import pandera_failures

SPEC = {
    "tables": {
        "customers": {"rows": [1, 10], "unique": [["id"]], "not_null": ["id", "account"]},
        "usage": {
            "unique": [["customer_id", "day"]],
            "references": {"customer_id": "customers.id"},
            "range": {"tickets": [0, 100]},
            "allowed": {"status": ["billed", "credited"]},
        },
    }
}
FRAMES = {
    "customers": pd.DataFrame({"id": ["cus_1", "cus_2"], "account": ["acc_1", None]}),
    "usage": pd.DataFrame(
        {
            "customer_id": ["cus_1", "cus_1", "cus_9"],
            "day": ["2026-11-03", "2026-11-03", "2026-11-04"],
            "tickets": [2, 1, -1],
            "status": ["billed", "billed", "lost"],
        }
    ),
}


def test_pandera_finds_what_our_checks_find():
    ours = {(r.check, r.target) for r in run_checks(checks_from_spec(SPEC), FRAMES) if not r.passed}
    assert ours == {
        ("not null", "customers.account"),
        ("unique", "usage(customer_id, day)"),
        ("references", "usage.customer_id -> customers.id"),
        ("range", "usage.tickets"),
        ("allowed values", "usage.status"),
    }
    theirs = pandera_failures(SPEC, FRAMES)
    assert set(theirs["table"]) == {"customers", "usage"}
    assert set(theirs["check"]) == {
        "not_nullable",
        "multiple_fields_uniqueness",
        "references customers.id",
        "in_range(0, 100)",
        "isin(['billed', 'credited'])",
    }


def test_clean_data_has_no_pandera_failures():
    clean = {"customers": FRAMES["customers"].fillna("acc_2"), "usage": FRAMES["usage"].iloc[[0]]}
    assert pandera_failures(SPEC, clean).empty
