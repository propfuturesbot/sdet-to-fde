"""The knowledge base: ingest documents (chunk, embed, index) and retrieve chunks for a question.

Pipeline stages, each replaceable on its own: parse -> chunk -> embed -> index -> (vector + BM25) -> fuse ->
rerank -> answer. The vector index, the embedder and the reranker are injected through Protocols.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from helios_rag.chunk import Chunk, chunk_by_structure
from helios_rag.freshness import SyncPlan, content_hash, plan_sync
from helios_rag.index import BM25, Scored, VectorIndex, reciprocal_rank_fusion
from helios_rag.parse import Document
from helios_rag.permissions import audience_filter
from llmkit import Embedder


class Reranker(Protocol):
    """A second, slower model that reads the question and each candidate together (a cross-encoder) and
    re-sorts the top candidates. Not used by default: the hook is here so one can be dropped in and measured
    against the hit rate, rather than assumed to help."""

    def rerank(self, question: str, hits: list[Scored]) -> list[Scored]: ...


@dataclass(frozen=True)
class Retrieval:
    hits: list[Scored]
    best_similarity: float
    """The highest cosine similarity of any chunk the asker may see: the evidence that anything relevant
    exists at all. Fused RRF scores are ranks, not evidence, so the refusal threshold uses this instead."""


@dataclass
class KnowledgeBase:
    embedder: Embedder
    index: VectorIndex
    chunker: Callable[[Document], list[Chunk]] = chunk_by_structure
    doc_prefix: str = ""
    query_prefix: str = ""
    reranker: Reranker | None = None
    bm25: BM25 = field(default_factory=BM25)
    hashes: dict[str, str] = field(default_factory=dict)

    def sync(self, docs: Sequence[Document]) -> SyncPlan:
        """Bring the index in line with `docs`: embed new and changed documents, drop old and retired ones."""
        plan = plan_sync(self.hashes, docs)
        for slug in [*plan.delete, *(doc.slug for doc in plan.update)]:
            self.index.remove(slug)
            self.bm25.remove(slug)
            self.hashes.pop(slug, None)
        changed = [*plan.add, *plan.update]
        chunks = [chunk for doc in changed for chunk in self.chunker(doc)]
        if chunks:
            vectors = self.embedder.embed([self.doc_prefix + c.embed_text for c in chunks])
            self.index.add(chunks, vectors)
            self.bm25.add(chunks)
        self.hashes.update({doc.slug: content_hash(doc) for doc in changed})
        return plan

    def search(self, question: str, role: str, k: int = 5, candidates: int = 20) -> Retrieval:
        """Hybrid search over the chunks `role` may read: top `candidates` from each search, fused, top k."""
        filters = audience_filter(role)
        (query,) = self.embedder.embed([self.query_prefix + question])
        by_vector = self.index.search(query, candidates, filters)
        by_keyword = self.bm25.search(question, candidates, filters)
        fused = reciprocal_rank_fusion([[s.chunk for s in by_vector], [s.chunk for s in by_keyword]])
        if self.reranker:
            fused = self.reranker.rerank(question, fused)
        best = by_vector[0].score if by_vector else 0.0
        return Retrieval(fused[:k], best)
