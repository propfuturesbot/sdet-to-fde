"""An embedding cache on disk, so tests and CI never need an embedding model.

Vectors are keyed by a SHA-256 of the exact text, so a changed chunk is a cache miss, never a stale vector.
With no inner embedder (replay), a miss raises instead of quietly falling back to something else: the same
rule as llmkit's ReplayClient.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
from llmkit.embed import Vector

from llmkit import Embedder


class EmbeddingCacheMiss(LookupError):
    """Replay found no cached vector for this text."""


def _key(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:24]


class CachedEmbedder:
    def __init__(self, path: Path, inner: Embedder | None = None, dim: int = 768) -> None:
        self.path = path
        self.inner = inner
        self.dim = inner.dim if inner else dim
        self._vectors: dict[str, Vector] = {}
        self._dirty = False
        self._vectors.update(self._load())

    def embed(self, texts: list[str]) -> list[Vector]:
        missing = list(dict.fromkeys(t for t in texts if _key(t) not in self._vectors))
        if missing:
            if self.inner is None:
                raise EmbeddingCacheMiss(
                    f"{len(missing)} text(s) not in {self.path}, e.g. {missing[0][:60]!r}; "
                    "record them with projects/p06-rag/scripts/record.py"
                )
            for text, vector in zip(missing, self.inner.embed(missing), strict=True):
                self._vectors[_key(text)] = vector
            self._dirty = True
        return [self._vectors[_key(t)] for t in texts]

    def _load(self) -> dict[str, Vector]:
        if not self.path.exists():
            return {}
        with np.load(self.path) as data:
            return dict(zip(data["keys"].tolist(), data["vectors"], strict=True))

    def save(self) -> None:
        """Merge with the file first, so two recorders (one per tree) never drop each other's vectors."""
        if not self._dirty:
            return
        self._vectors = {**self._load(), **self._vectors}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        keys = sorted(self._vectors)
        np.savez_compressed(
            self.path, keys=np.array(keys), vectors=np.vstack([self._vectors[k] for k in keys])
        )
        self._dirty = False
