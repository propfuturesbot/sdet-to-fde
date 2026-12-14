"""Project 12 fixtures: the tree under test, and the task 2 database and CSV."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from _tree import use_tree

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.hookimpl(trylast=True)
def pytest_configure(config: pytest.Config) -> None:
    """Put the chosen tree on sys.path, after the root conftest has turned --tree into SDET_TREE."""
    use_tree(__file__)


@pytest.fixture
def support_db() -> Iterator[sqlite3.Connection]:
    """The task 2 helpdesk, loaded fresh into memory for each test."""
    db = sqlite3.connect(":memory:")
    db.executescript((DATA / "support.sql").read_text(encoding="utf-8"))
    yield db
    db.close()


@pytest.fixture
def contacts_csv() -> Path:
    return DATA / "contacts.csv"
