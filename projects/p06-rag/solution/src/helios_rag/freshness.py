"""Keeping the index fresh: re-index only documents whose content changed, and delete retired ones.

Each indexed document is remembered by a content hash (SHA-256 of its text and metadata). Comparing the stored
hashes with the current corpus is two set differences and one lookup per document: O(n) for n documents, and
re-embedding only what changed keeps a nightly sync cheap.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from helios_rag.parse import Document


def content_hash(doc: Document) -> str:
    """Metadata is part of the hash: a new version or audience must re-index even if the text is the same."""
    key = f"{doc.title}\n{doc.version}\n{doc.updated_at}\n{doc.audience}\n{doc.text}"
    return hashlib.sha256(key.encode()).hexdigest()


@dataclass(frozen=True)
class SyncPlan:
    add: tuple[Document, ...]
    update: tuple[Document, ...]
    delete: tuple[str, ...]
    unchanged: int

    def as_dict(self) -> dict[str, int]:
        return {
            "added": len(self.add),
            "updated": len(self.update),
            "deleted": len(self.delete),
            "unchanged": self.unchanged,
        }


def plan_sync(indexed: Mapping[str, str], docs: Sequence[Document]) -> SyncPlan:
    """`indexed` maps slug -> hash of what is in the index now; `docs` is the corpus as it is today."""
    current = {doc.slug: doc for doc in docs}
    add = tuple(doc for slug, doc in current.items() if slug not in indexed)
    update = tuple(
        doc for slug, doc in current.items() if slug in indexed and indexed[slug] != content_hash(doc)
    )
    delete = tuple(sorted(indexed.keys() - current.keys()))
    return SyncPlan(add, update, delete, len(current) - len(add) - len(update))
