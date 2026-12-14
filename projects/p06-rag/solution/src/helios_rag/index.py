"""Finding chunks: vector search (in memory or in Postgres with pgvector), BM25 keyword search, and the two
fused with reciprocal rank fusion.

Vector search finds chunks that mean the same thing in other words ("money back" ~ "refund"). Keyword search
finds exact tokens a vector blurs: `X-RateLimit-Reset`, `idempotency_conflict`, `$39`. Hybrid search runs both
and merges the two rankings, which is more robust than either alone.
"""

from __future__ import annotations

import heapq
import json
import math
import re
from collections import Counter, defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any, Protocol

import numpy as np
from llmkit.embed import Vector

from helios_rag.chunk import Chunk

Filters = Mapping[str, Collection[str]]
"""Metadata filters: field name -> allowed values, e.g. {"audience": {"public"}}. Every field must match."""

FILTERABLE = ("audience", "category", "doc_slug")


@dataclass(frozen=True)
class Scored:
    chunk: Chunk
    score: float


def matches(chunk: Chunk, filters: Filters | None) -> bool:
    return not filters or all(getattr(chunk, name) in allowed for name, allowed in filters.items())


class VectorIndex(Protocol):
    """Where chunk vectors live. In memory for a thousand chunks, a database when there are millions or many
    processes; the retriever cannot tell which (dependency inversion)."""

    def add(self, chunks: Sequence[Chunk], vectors: Sequence[Vector]) -> None: ...

    def remove(self, doc_slug: str) -> None: ...

    def search(self, query: Vector, k: int, filters: Filters | None = None) -> list[Scored]: ...


class InMemoryIndex:
    """Brute force: one matrix of unit vectors, one matrix-vector product per query.

    Cosine similarity of unit vectors is their dot product, so `matrix @ query` scores all n chunks in
    O(n·d) (d = 768 dimensions for nomic-embed-text). For ~1,000 chunks that is under a millisecond and exact.
    Approximate indexes (HNSW, IVF) trade exactness for sub-linear search; they pay off at millions of rows.
    """

    def __init__(self) -> None:
        self._chunks: list[Chunk] = []
        self._matrix = np.zeros((0, 0), dtype=np.float32)

    def __len__(self) -> int:
        return len(self._chunks)

    def add(self, chunks: Sequence[Chunk], vectors: Sequence[Vector]) -> None:
        if not chunks:
            return
        rows = np.vstack([_unit(v) for v in vectors])
        self._matrix = rows if not self._chunks else np.vstack([self._matrix, rows])
        self._chunks += chunks

    def remove(self, doc_slug: str) -> None:
        keep = [i for i, c in enumerate(self._chunks) if c.doc_slug != doc_slug]
        self._chunks = [self._chunks[i] for i in keep]
        self._matrix = self._matrix[keep]

    def search(self, query: Vector, k: int, filters: Filters | None = None) -> list[Scored]:
        if not self._chunks:
            return []
        scores = self._matrix @ _unit(query)
        allowed = [i for i, c in enumerate(self._chunks) if matches(c, filters)]
        # Filter first, then take the top k: filtering after top-k could return fewer than k results.
        best = heapq.nlargest(k, allowed, key=lambda i: scores[i])
        return [Scored(self._chunks[i], float(scores[i])) for i in best]


def _unit(v: Vector) -> Vector:
    norm = float(np.linalg.norm(v))
    return v / norm if norm else v


class PgVectorIndex:
    """The same index in Postgres with the pgvector extension, through pg8000 (pure Python driver).

    `<=>` is pgvector's cosine distance (1 - cosine similarity). Without an index Postgres scans every row,
    exactly like InMemoryIndex; `CREATE INDEX ... USING hnsw (embedding vector_cosine_ops)` makes it
    approximate and sub-linear. Filters become a WHERE clause, so they run before the LIMIT, as they must.
    """

    def __init__(self, connection: Any, dim: int, table: str = "help_chunks") -> None:
        if not re.fullmatch(r"[a-z_][a-z0-9_]*", table):
            raise ValueError(f"bad table name {table!r}")
        self._db = connection
        self._table = table
        self._db.run("CREATE EXTENSION IF NOT EXISTS vector")
        self._db.run(
            f"CREATE TABLE IF NOT EXISTS {table} (id text PRIMARY KEY, doc_slug text NOT NULL,"
            f" audience text NOT NULL, category text NOT NULL, chunk jsonb NOT NULL, embedding vector({dim}))"
        )

    def add(self, chunks: Sequence[Chunk], vectors: Sequence[Vector]) -> None:
        for chunk, vector in zip(chunks, vectors, strict=True):
            self._db.run(
                f"INSERT INTO {self._table} VALUES (:id, :slug, :aud, :cat, CAST(:chunk AS jsonb),"
                " CAST(:vec AS vector)) ON CONFLICT (id) DO UPDATE SET chunk = excluded.chunk,"
                " embedding = excluded.embedding, audience = excluded.audience, category = excluded.category",
                id=chunk.id,
                slug=chunk.doc_slug,
                aud=chunk.audience,
                cat=chunk.category,
                chunk=_chunk_json(chunk),
                vec=_vector_literal(vector),
            )

    def remove(self, doc_slug: str) -> None:
        self._db.run(f"DELETE FROM {self._table} WHERE doc_slug = :slug", slug=doc_slug)

    def search(self, query: Vector, k: int, filters: Filters | None = None) -> list[Scored]:
        where, params = ["TRUE"], {"q": _vector_literal(query), "k": k}
        for n, (name, allowed) in enumerate((filters or {}).items()):
            if name not in FILTERABLE:
                raise ValueError(f"cannot filter on {name!r}")
            where.append(f"{name} = ANY(CAST(:f{n} AS text[]))")
            params[f"f{n}"] = list(allowed)
        rows = self._db.run(
            f"SELECT chunk, 1 - (embedding <=> CAST(:q AS vector)) FROM {self._table}"
            f" WHERE {' AND '.join(where)} ORDER BY embedding <=> CAST(:q AS vector) LIMIT :k",
            **params,
        )
        return [Scored(_chunk_from_json(row[0]), float(row[1])) for row in rows]


def _vector_literal(v: Vector) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in v.tolist()) + "]"


def _chunk_json(chunk: Chunk) -> str:
    return json.dumps({**asdict(chunk), "updated_at": chunk.updated_at.isoformat()})


def _chunk_from_json(data: Any) -> Chunk:
    fields = json.loads(data) if isinstance(data, str) else dict(data)
    return Chunk(**{**fields, "updated_at": date.fromisoformat(fields["updated_at"])})


# --- Keyword search ------------------------------------------------------------------------------------

_TOKEN = re.compile(r"[a-z0-9$]+(?:[.,_-][a-z0-9]+)*")
_STOP = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "does",
        "for",
        "from",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "my",
        "of",
        "on",
        "or",
        "our",
        "the",
        "this",
        "to",
        "we",
        "what",
        "when",
        "which",
        "with",
        "you",
        "your",
    }
)


def tokenize(text: str) -> list[str]:
    """Lowercase words, keeping tokens like `x-ratelimit-reset`, `$39` and `10,000` whole."""
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


class BM25:
    """Okapi BM25 over an inverted index (term -> {chunk id: term count}).

    score(q, d) = sum over query terms t of  idf(t) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * |d| / avgdl))
    idf(t) = ln(1 + (N - df + 0.5) / (df + 0.5))

    tf is how often t occurs in d; k1 = 1.2 caps its effect (the 10th mention adds little); b = 0.75 scales
    by length, so a long chunk does not win just by having more words; rare terms (low df) weigh most.
    A query only touches the postings of its own terms, not every chunk.
    """

    def __init__(self, k1: float = 1.2, b: float = 0.75) -> None:
        self.k1, self.b = k1, b
        self._chunks: dict[str, Chunk] = {}
        self._lengths: dict[str, int] = {}
        self._postings: defaultdict[str, dict[str, int]] = defaultdict(dict)

    def __len__(self) -> int:
        return len(self._chunks)

    def add(self, chunks: Sequence[Chunk]) -> None:
        for chunk in chunks:
            terms = Counter(tokenize(chunk.embed_text))
            self._chunks[chunk.id] = chunk
            self._lengths[chunk.id] = sum(terms.values())
            for term, count in terms.items():
                self._postings[term][chunk.id] = count

    def remove(self, doc_slug: str) -> None:
        gone = {cid for cid, c in self._chunks.items() if c.doc_slug == doc_slug}
        for cid in gone:
            del self._chunks[cid], self._lengths[cid]
        for term in list(self._postings):
            postings = self._postings[term]
            for cid in gone & postings.keys():
                del postings[cid]
            if not postings:
                del self._postings[term]

    def search(self, query: str, k: int, filters: Filters | None = None) -> list[Scored]:
        n = len(self._chunks)
        if not n:
            return []
        avgdl = sum(self._lengths.values()) / n
        scores: defaultdict[str, float] = defaultdict(float)
        for term in set(tokenize(query)):
            postings = self._postings.get(term, {})
            idf = math.log(1 + (n - len(postings) + 0.5) / (len(postings) + 0.5))
            for cid, tf in postings.items():
                norm = tf + self.k1 * (1 - self.b + self.b * self._lengths[cid] / avgdl)
                scores[cid] += idf * tf * (self.k1 + 1) / norm
        allowed = (cid for cid in scores if matches(self._chunks[cid], filters))
        # A heap keeps the k best of m candidates in O(m log k), cheaper than sorting all m.
        best = heapq.nlargest(k, allowed, key=lambda cid: (scores[cid], cid))
        return [Scored(self._chunks[cid], scores[cid]) for cid in best]


def reciprocal_rank_fusion(rankings: Sequence[Sequence[Chunk]], k: int = 60) -> list[Scored]:
    """Merge rankings by position only: score(d) = sum over rankings of 1 / (k + rank of d), rank from 1.

    BM25 scores (0 to ~30) and cosine similarities (-1 to 1) are not on one scale, so adding them is
    meaningless; ranks are. k = 60 (from the original paper) flattens the curve, so being 1st instead of 2nd
    matters little and a chunk both searches like beats one only a single search loves. Ties break by id.
    """
    fused: defaultdict[str, float] = defaultdict(float)
    by_id: dict[str, Chunk] = {}
    for ranking in rankings:
        for rank, chunk in enumerate(ranking, start=1):
            fused[chunk.id] += 1 / (k + rank)
            by_id[chunk.id] = chunk
    order = sorted(fused, key=lambda cid: (-fused[cid], cid))
    return [Scored(by_id[cid], fused[cid]) for cid in order]
