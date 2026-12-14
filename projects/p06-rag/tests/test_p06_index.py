"""Search on small examples with exact expected rankings: BM25, reciprocal rank fusion, the vector index."""

from __future__ import annotations

import math
from datetime import date

import numpy as np
import pytest
from helios_rag.chunk import Chunk
from helios_rag.index import BM25, InMemoryIndex, reciprocal_rank_fusion, tokenize


def chunk(cid: str, text: str, audience: str = "public") -> Chunk:
    return Chunk(cid, cid, "", "", 1, date(2026, 1, 1), None, "", audience, text)


DOCS = [
    chunk("a", "refund refund refund policy"),
    chunk("b", "refund window is thirty days for annual plans and monthly plans and more words here"),
    chunk("c", "rate limit headers"),
]


def test_p06_tokens_keep_headers_prices_and_numbers_whole() -> None:
    assert tokenize("The X-RateLimit-Reset header, $39 and 10,000 tickets") == [
        "x-ratelimit-reset",
        "header",
        "$39",
        "10,000",
        "tickets",
    ]


def test_p06_bm25_ranks_by_term_frequency_and_length() -> None:
    bm25 = BM25()
    bm25.add(DOCS)
    hits = bm25.search("refund", k=3)
    assert [h.chunk.id for h in hits] == ["a", "b"]  # "c" has no query term: not a hit
    n, df = 3, 2
    idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
    avgdl = (4 + 11 + 3) / 3  # lengths after stop words (is, for, and) are dropped
    expected_a = idf * 3 * 2.2 / (3 + 1.2 * (1 - 0.75 + 0.75 * 4 / avgdl))
    assert hits[0].score == pytest.approx(expected_a)


def test_p06_bm25_rare_terms_weigh_more() -> None:
    bm25 = BM25()
    bm25.add(DOCS)
    assert [h.chunk.id for h in bm25.search("refund headers", k=3)] == ["c", "a", "b"]


def test_p06_bm25_remove_forgets_a_document() -> None:
    bm25 = BM25()
    bm25.add(DOCS)
    bm25.remove("a")
    assert [h.chunk.id for h in bm25.search("refund", k=3)] == ["b"]
    assert len(bm25) == 2


def test_p06_rrf_rewards_agreement_between_rankings() -> None:
    a, b, c, d, e = (chunk(x, x) for x in "abcde")
    fused = reciprocal_rank_fusion([[a, b, c], [d, b, e]])
    assert [s.chunk.id for s in fused] == ["b", "a", "d", "c", "e"]  # 2nd twice beats 1st once
    assert [s.score for s in fused[:2]] == pytest.approx([2 / 62, 1 / 61])


def test_p06_rrf_breaks_ties_by_id() -> None:
    a, b = chunk("a", ""), chunk("b", "")
    assert [s.chunk.id for s in reciprocal_rank_fusion([[b, a], [a, b]])] == ["a", "b"]


def vec(*xs: float) -> np.ndarray:
    return np.array(xs, dtype=np.float32)


def test_p06_vector_index_returns_the_k_nearest_by_cosine() -> None:
    index = InMemoryIndex()
    index.add(DOCS, [vec(1, 0, 0), vec(1, 1, 0), vec(0, 0, 1)])
    hits = index.search(vec(2, 0, 0), k=2)
    assert [h.chunk.id for h in hits] == ["a", "b"]
    assert [round(h.score, 4) for h in hits] == [1.0, round(1 / math.sqrt(2), 4)]


def test_p06_filters_apply_before_top_k() -> None:
    index = InMemoryIndex()
    docs = [chunk("secret", "x", "internal"), chunk("open", "y")]
    index.add(docs, [vec(1, 0), vec(0, 1)])
    hits = index.search(vec(1, 0), k=1, filters={"audience": {"public"}})
    assert [h.chunk.id for h in hits] == ["open"]


def test_p06_vector_index_remove() -> None:
    index = InMemoryIndex()
    index.add(DOCS, [vec(1, 0, 0), vec(1, 1, 0), vec(0, 0, 1)])
    index.remove("a")
    assert [h.chunk.id for h in index.search(vec(1, 0, 0), k=3)] == ["b", "c"]
    assert len(index) == 2
