"""Billing from Postgres (lesson 4.22): the same queries must give the same reconciliation as SQLite.
Needs `make up` (or `make billing-pg`); skipped when no Postgres answers, as in CI."""

from __future__ import annotations

import pytest
from reconcile.db import PostgresDatabase, PostgresSettings, postgres_reachable
from reconcile.reconcile import reconcile
from reconcile.report import to_json


def test_settings_from_dsn(monkeypatch):
    monkeypatch.setenv("PG_DSN", "postgresql://alice:s%40cret@db.local:6543/ledger")
    assert PostgresSettings.from_env() == PostgresSettings("db.local", 6543, "alice", "s@cret", "ledger")


def test_settings_default_to_compose(monkeypatch):
    for name in ("PG_DSN", "PGHOST", "PGPORT", "PGUSER", "PGPASSWORD", "PGDATABASE"):
        monkeypatch.delenv(name, raising=False)
    assert PostgresSettings.from_env() == PostgresSettings("localhost", 5432, "course", "course", "billing")


@pytest.fixture(scope="module")
def postgres():
    if not postgres_reachable():
        pytest.skip("no Postgres reachable (start it with `make up`)")
    db = PostgresDatabase()
    yield db
    db.close()


def test_postgres_billing_reconciles_like_sqlite(seeded, postgres):
    helpdesk, billing = seeded
    from_pg, from_sqlite = to_json(reconcile(helpdesk, postgres)), to_json(reconcile(helpdesk, billing))
    from_pg.pop("sources")
    from_sqlite.pop("sources")
    assert from_pg == from_sqlite
