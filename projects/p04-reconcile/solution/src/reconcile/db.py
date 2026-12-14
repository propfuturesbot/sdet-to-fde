"""Read-only access to the two systems: the helpdesk (SQLite) and billing (SQLite, or Postgres under Docker).

Both backends expose one method, `query(name, **params) -> list[dict]`, so the reconciliation never knows
which database it is reading. Queries live in `sql/*.sql` and take `:name` parameters, a style both
sqlite3 and pg8000.native understand; values are always passed separately from the SQL text (no string
building, no SQL injection).
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import unquote, urlparse

import pg8000.native

SQL_DIR = Path(__file__).parent / "sql"
DEFAULT_HELPDESK = Path("data/generated/helpdesk.db")
DEFAULT_BILLING = Path("data/generated/billing.db")

Row = dict[str, Any]


def load_sql(name: str) -> str:
    return (SQL_DIR / f"{name}.sql").read_text()


def _plain(value: Any) -> Any:
    """Postgres returns DATE as `date` and SUM as int or Decimal; SQLite returns text and int. Normalise so
    the same comparison code works on both."""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return int(value)
    return value


class Database(Protocol):
    label: str

    def query(self, name: str, **params: Any) -> list[Row]: ...


class SqliteDatabase:
    def __init__(self, path: Path) -> None:
        if not path.is_file():
            raise FileNotFoundError(f"{path} does not exist (run `uv run helios seed` first)")
        # mode=ro: a reconciliation only reads, and a typo in the path must not create an empty db.
        self._conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self._conn.row_factory = sqlite3.Row
        self.label = f"SQLite {path}"

    def query(self, name: str, **params: Any) -> list[Row]:
        rows = self._conn.execute(load_sql(name), params).fetchall()
        # sqlite3.Row iterates over values, not names, so .keys() is needed here.
        return [{k: _plain(row[k]) for k in row.keys()} for row in rows]  # noqa: SIM118


@dataclass(frozen=True)
class PostgresSettings:
    """Defaults match compose.yaml (`make up` / `make billing-pg`)."""

    host: str = "localhost"
    port: int = 5432
    user: str = "course"
    password: str = "course"
    database: str = "billing"

    @classmethod
    def from_env(cls) -> PostgresSettings:
        """PG_DSN (postgresql://user:password@host:port/db) wins; otherwise the standard PG* variables."""
        dsn = os.environ.get("PG_DSN")
        if dsn:
            url = urlparse(dsn)
            return cls(
                host=url.hostname or cls.host,
                port=url.port or cls.port,
                user=unquote(url.username or cls.user),
                password=unquote(url.password or cls.password),
                database=url.path.lstrip("/") or cls.database,
            )
        return cls(
            host=os.environ.get("PGHOST", cls.host),
            port=int(os.environ.get("PGPORT", cls.port)),
            user=os.environ.get("PGUSER", cls.user),
            password=os.environ.get("PGPASSWORD", cls.password),
            database=os.environ.get("PGDATABASE", cls.database),
        )


class PostgresDatabase:
    def __init__(self, settings: PostgresSettings | None = None, timeout: float = 5.0) -> None:
        s = settings or PostgresSettings.from_env()
        self._conn = pg8000.native.Connection(
            user=s.user, password=s.password, host=s.host, port=s.port, database=s.database, timeout=timeout
        )
        self.label = f"Postgres {s.host}:{s.port}/{s.database}"

    def close(self) -> None:
        self._conn.close()

    def query(self, name: str, **params: Any) -> list[Row]:
        rows = self._conn.run(load_sql(name), **params)
        columns = [c["name"] for c in self._conn.columns or []]
        return [{k: _plain(v) for k, v in zip(columns, row, strict=True)} for row in rows]


def postgres_reachable(settings: PostgresSettings | None = None) -> bool:
    try:
        PostgresDatabase(settings, timeout=2.0).close()
    except Exception:
        return False
    return True
