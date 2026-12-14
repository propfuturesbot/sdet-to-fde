"""The SQL files on their own: each query against data whose answer is known (lesson 4.33)."""

from __future__ import annotations

import shutil
import sqlite3
from collections import Counter

from reconcile.db import SQL_DIR, SqliteDatabase
from reconcile.reconcile import helpdesk_counts, utc_day


def test_every_query_runs(golden):
    helpdesk, billing = golden
    params = {"account_id": "acc_0001", "customer_id": "cus_0001", "limit": 5}
    for path in sorted(SQL_DIR.glob("*.sql")):
        db = helpdesk if path.stem.startswith("helpdesk") else billing
        needed = {k: v for k, v in params.items() if f":{k}" in path.read_text()}
        assert isinstance(db.query(path.stem, **needed), list), path.name


def test_totals(golden):
    helpdesk, billing = golden
    assert helpdesk.query("helpdesk_total") == [{"tickets": 10}]
    assert billing.query("billing_total") == [{"tickets": 10}]


def test_group_by_account(golden):
    helpdesk, _ = golden
    assert helpdesk.query("helpdesk_tickets_per_account") == [
        {"account_id": "acc_0001", "tickets": 2},
        {"account_id": "acc_0002", "tickets": 3},
        {"account_id": "acc_0003", "tickets": 2},
        {"account_id": "acc_0004", "tickets": 3},
    ]


def test_utc_day_query_agrees_with_python(seeded):
    helpdesk, _ = seeded
    by_sql = {
        (r["account_id"], r["day"]): r["tickets"]
        for r in helpdesk.query("helpdesk_tickets_per_account_utc_day")
    }
    assert Counter(by_sql) == helpdesk_counts(helpdesk.query("helpdesk_ticket_times"), utc_day)


def test_left_join_keeps_every_usage_row(golden):
    _, billing = golden
    rows = billing.query("billing_usage")
    assert sum(r["tickets"] for r in rows) == 10
    assert [r["helpdesk_account_id"] for r in rows if r["customer_id"] == "cus_9104"] == [None]


def test_null_link_found_with_is_null(golden):
    _, billing = golden
    assert billing.query("billing_unlinked_customers") == [
        {"id": "cus_9104", "name": "Delta Robotics Inc", "timezone": "America/New_York"}
    ]


def test_parameters_are_values_not_sql(golden):
    helpdesk, _ = golden
    assert len(helpdesk.query("helpdesk_tickets_for_account", account_id="acc_0002", limit=2)) == 2
    assert helpdesk.query("helpdesk_tickets_for_account", account_id="x' OR '1'='1", limit=99) == []


def test_orphan_ticket_is_found(golden, tmp_path):
    copy = tmp_path / "helpdesk.db"
    shutil.copy(golden[0].label.removeprefix("SQLite "), copy)
    with sqlite3.connect(copy) as conn:
        conn.execute("INSERT INTO tickets VALUES (999, 'acc_9999', 'Who am I?', '2026-11-05 09:00:00')")
    conn.close()
    assert SqliteDatabase(copy).query("helpdesk_orphan_tickets") == [{"id": 999, "account_id": "acc_9999"}]
    assert len(SqliteDatabase(copy).query("helpdesk_ticket_times")) == 10  # the INNER JOIN drops the orphan
