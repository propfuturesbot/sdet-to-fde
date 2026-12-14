"""The whole backlog: read a helpdesk.db, tag and summarise each ticket, write JSONL without personal data."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from eval_runner.pii_scanner import scan_paths
from p05_fakes import PII_TICKET, FakeClient, tag_json
from ticket_ai.pipeline import TicketAI, run_backlog
from ticket_ai.routing import Router
from ticket_ai.tickets import SqliteTickets


def helpdesk_db(path: Path) -> Path:
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE tickets (id INTEGER PRIMARY KEY, account_id TEXT, subject TEXT, body TEXT)")
    db.executemany(
        "INSERT INTO tickets VALUES (?, ?, ?, ?)",
        [
            (PII_TICKET.id, PII_TICKET.account_id, PII_TICKET.subject, PII_TICKET.body),
            (10001, "acc_0001", "Locked out", "After three attempts the account was locked. a@example.com"),
        ],
    )
    db.commit()
    db.close()
    return path


def test_sqlite_source_reads_by_id_and_in_order(tmp_path: Path) -> None:
    tickets = SqliteTickets(helpdesk_db(tmp_path / "helpdesk.db"))
    assert [t.id for t in tickets.all()] == [10001, 10038]
    assert tickets.get(10038) == PII_TICKET and tickets.get(1) is None


def test_backlog_writes_one_line_per_ticket_without_personal_data(tmp_path: Path) -> None:
    small = FakeClient(tag_json("login", 0.9), tag_json("refund", 0.3), model="qwen3:1.7b")
    strong = FakeClient(tag_json("refund", 0.95), model="qwen3:4b")
    ai = TicketAI(Router(small, strong, 0.6), FakeClient("Refund for [ORDER_1]; contact [EMAIL_1]."))
    out = tmp_path / "results" / "backlog.jsonl"
    count = run_backlog(ai, SqliteTickets(helpdesk_db(tmp_path / "helpdesk.db")).all(), out)
    rows = [json.loads(line) for line in out.read_text().splitlines()]
    assert count == 2
    assert [(r["id"], r["label"], r["model"], r["escalated"]) for r in rows] == [
        (10001, "login", "qwen3:1.7b", False),
        (10038, "refund", "qwen3:4b", True),
    ]
    assert rows[0]["summary"] == "Refund for [ORDER_1]; contact [EMAIL_1]."
    assert rows[1]["input_tokens"] == 300  # small + strong + summary, 100 each
    assert scan_paths([out]) == []
