"""Keeping the index fresh: only changed documents are re-embedded; retired documents disappear."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from helios_rag.freshness import content_hash, plan_sync
from helios_rag.index import InMemoryIndex
from helios_rag.parse import Document
from helios_rag.retrieve import KnowledgeBase

from llmkit import HashingEmbedder


def doc(slug: str, text: str) -> Document:
    return Document(
        slug, slug.title(), "Billing and plans", date(2026, 1, 1), 1, "public", f"/help/{slug}", text
    )


class CountingEmbedder(HashingEmbedder):
    def __init__(self) -> None:
        super().__init__(dim=64)
        self.embedded: list[str] = []

    def embed(self, texts: list[str]):  # type: ignore[no-untyped-def]
        self.embedded += texts
        return super().embed(texts)


def test_p06_plan_sync_sorts_documents_into_add_update_delete() -> None:
    old = [doc("a", "one"), doc("b", "two"), doc("gone", "bye")]
    indexed = {d.slug: content_hash(d) for d in old}
    plan = plan_sync(indexed, [doc("a", "one"), doc("b", "two, edited"), doc("new", "hello")])
    assert [d.slug for d in plan.add] == ["new"]
    assert [d.slug for d in plan.update] == ["b"]
    assert plan.delete == ("gone",)
    assert plan.as_dict() == {"added": 1, "updated": 1, "deleted": 1, "unchanged": 1}


def test_p06_a_new_version_counts_as_a_change_even_with_the_same_text() -> None:
    a = doc("a", "same")
    assert content_hash(a) != content_hash(replace(a, version=2))


def test_p06_resync_embeds_only_what_changed() -> None:
    embedder = CountingEmbedder()
    kb = KnowledgeBase(embedder, InMemoryIndex())
    kb.sync([doc("a", "refunds take ten days"), doc("b", "rate limits")])
    embedder.embedded.clear()
    plan = kb.sync([doc("a", "refunds take ten days"), doc("b", "rate limits are 120 per minute")])
    assert plan.as_dict() == {"added": 0, "updated": 1, "deleted": 0, "unchanged": 1}
    assert embedder.embedded == ["B\n\nrate limits are 120 per minute"]


def test_p06_a_retired_document_disappears_from_both_searches() -> None:
    kb = KnowledgeBase(HashingEmbedder(dim=64), InMemoryIndex())
    kb.sync([doc("old", "refund window fourteen days"), doc("new", "refund window thirty days")])
    kb.sync([doc("new", "refund window thirty days")])
    hits = kb.search("refund window fourteen days", role="customer", k=5).hits
    assert {h.chunk.doc_slug for h in hits} == {"new"}
    assert set(kb.hashes) == {"new"}
