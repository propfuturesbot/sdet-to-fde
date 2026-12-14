"""The pgvector index answers like the in-memory one. Needs the course Postgres (`make up`); skipped without.

Connection settings come from P06_PG_HOST / P06_PG_PORT / P06_PG_USER / P06_PG_PASSWORD / P06_PG_DATABASE,
defaulting to the course compose file's (fake, local-only) values.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import date
from typing import Any

import numpy as np
import pg8000.native
import pytest
from helios_rag.chunk import Chunk
from helios_rag.index import InMemoryIndex, PgVectorIndex

TABLE = "p06_test_chunks"


@pytest.fixture
def pg() -> Iterator[Any]:
    try:
        conn = pg8000.native.Connection(
            host=os.environ.get("P06_PG_HOST", "localhost"),
            port=int(os.environ.get("P06_PG_PORT", "5432")),
            user=os.environ.get("P06_PG_USER", "course"),
            password=os.environ.get("P06_PG_PASSWORD", "course"),
            database=os.environ.get("P06_PG_DATABASE", "billing"),
            timeout=3,
        )
    except (OSError, pg8000.native.InterfaceError, pg8000.native.DatabaseError) as exc:
        pytest.skip(f"Postgres with pgvector is not reachable: {exc}")
    conn.run(f"DROP TABLE IF EXISTS {TABLE}")
    yield conn
    conn.run(f"DROP TABLE IF EXISTS {TABLE}")
    conn.close()


def chunk(cid: str, audience: str = "public") -> Chunk:
    return Chunk(cid, cid, cid.title(), "Billing and plans", 1, date(2026, 1, 1), None, "", audience, cid)


CHUNKS = [chunk("a"), chunk("b"), chunk("c", "internal")]
VECTORS = [np.array(v, dtype=np.float32) for v in ([1, 0, 0], [1, 1, 0], [0.9, 0.1, 0])]


def test_p06_pgvector_matches_the_in_memory_index(pg) -> None:
    memory, db = InMemoryIndex(), PgVectorIndex(pg, dim=3, table=TABLE)
    for index in (memory, db):
        index.add(CHUNKS, VECTORS)
    query = np.array([1, 0.2, 0], dtype=np.float32)
    for filters in (None, {"audience": {"public"}}):
        expected = [(h.chunk, round(h.score, 5)) for h in memory.search(query, 3, filters)]
        assert [(h.chunk, round(h.score, 5)) for h in db.search(query, 3, filters)] == expected


def test_p06_pgvector_remove_and_upsert(pg) -> None:
    db = PgVectorIndex(pg, dim=3, table=TABLE)
    db.add(CHUNKS, VECTORS)
    db.add(CHUNKS[:1], VECTORS[:1])  # the same chunk again: an upsert, not a second row
    db.remove("b")
    assert [h.chunk.id for h in db.search(VECTORS[0], 5)] == ["a", "c"]
