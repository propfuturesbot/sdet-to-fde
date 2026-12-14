"""Project 4 fixtures: the golden dataset (tiny, every answer known) and a freshly seeded full dataset."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from _tree import use_tree

use_tree(__file__)

from helios.seed import build  # noqa: E402
from reconcile.db import SqliteDatabase  # noqa: E402

GOLDEN = Path(__file__).parent / "golden"


def _load(sql_file: Path, db_file: Path) -> SqliteDatabase:
    with sqlite3.connect(db_file) as conn:
        conn.executescript(sql_file.read_text())
    conn.close()
    return SqliteDatabase(db_file)


@pytest.fixture(scope="session")
def golden(tmp_path_factory: pytest.TempPathFactory) -> tuple[SqliteDatabase, SqliteDatabase]:
    d = tmp_path_factory.mktemp("golden")
    return _load(GOLDEN / "helpdesk.sql", d / "helpdesk.db"), _load(GOLDEN / "billing.sql", d / "billing.db")


@pytest.fixture(scope="session")
def seed_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    d = tmp_path_factory.mktemp("seed")
    build(d)
    return d


@pytest.fixture(scope="session")
def seeded(seed_dir: Path) -> tuple[SqliteDatabase, SqliteDatabase]:
    return SqliteDatabase(seed_dir / "helpdesk.db"), SqliteDatabase(seed_dir / "billing.db")
