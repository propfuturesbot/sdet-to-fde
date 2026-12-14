"""Shared test setup: pick the tree under test, and give tests small backlogs to read."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from _tree import use_tree


@pytest.hookimpl(trylast=True)
def pytest_configure(config: pytest.Config) -> None:
    """Put the chosen tree on sys.path. trylast, because the root conftest turns --tree into SDET_TREE first
    (calling use_tree at import time would run too early when pytest is pointed at this folder)."""
    use_tree(__file__)


DATA = Path(__file__).resolve().parents[1] / "data"
HEADER = "id,account_id,subject,status,priority,channel,language,created_at,updated_at,tags"
CLEAN_ROWS = [
    "1,acc_0001,Can't log in,open,high,email,en,2026-11-01T09:00:00Z,2026-11-01T10:00:00Z,login;auth",
    "2,acc_0001,Charged twice,pending,normal,chat,en,2026-11-10T09:00:00Z,2026-11-10T10:00:00Z,billing",
    "3,acc_0002,Where is my refund?,solved,low,web,es,2026-11-20T09:00:00Z,2026-11-21T10:00:00Z,refund",
    "4,acc_0003,Webhook fails,open,urgent,phone,en,2026-10-01T09:00:00Z,2026-10-02T10:00:00Z,integration",
    "5,acc_0001,Export to CSV,closed,normal,email,de,2026-11-30T09:00:00Z,2026-11-30T10:00:00Z,data",
]


@pytest.fixture
def small_backlog_csv() -> Path:
    """The committed 21-row sample with every planted problem in it."""
    return DATA / "backlog-small.csv"


@pytest.fixture
def good_row() -> str:
    """One well-formed ticket line."""
    return CLEAN_ROWS[0]


@pytest.fixture
def write_csv(tmp_path: Path) -> Callable[[list[str]], Path]:
    """Write a CSV with the export header and the given lines into a temporary folder; return its path."""

    def write(lines: list[str]) -> Path:
        path = tmp_path / "backlog.csv"
        path.write_text("\n".join([HEADER, *lines]) + "\n", encoding="utf-8")
        return path

    return write


@pytest.fixture
def clean_csv(write_csv: Callable[[list[str]], Path]) -> Path:
    """Five well-formed tickets: what every tree must get right."""
    return write_csv(CLEAN_ROWS)
