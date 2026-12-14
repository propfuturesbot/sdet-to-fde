"""Embeddings: text in, a vector out, so that similar meaning lands close together.

`Embedder` is the interface. `OllamaEmbedder` calls a real embedding model. `HashingEmbedder` needs no model
at all: it hashes words and word pairs into a fixed-size vector (the "hashing trick"). It only captures shared
words, not meaning, but it is free, instant and deterministic, which is what tests and CI need.
"""

from __future__ import annotations

import hashlib
import re
from typing import Protocol

import httpx
import numpy as np
from numpy.typing import NDArray

Vector = NDArray[np.float32]
_WORD = re.compile(r"[a-z0-9]+")


class Embedder(Protocol):
    dim: int

    def embed(self, texts: list[str]) -> list[Vector]: ...


def cosine(a: Vector, b: Vector) -> float:
    """Cosine similarity: 1.0 means pointing the same way. O(d) for d dimensions."""
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denom) if denom else 0.0


class HashingEmbedder:
    def __init__(self, dim: int = 512) -> None:
        self.dim = dim

    def _features(self, text: str) -> list[str]:
        words = _WORD.findall(text.lower())
        return words + [f"{a}_{b}" for a, b in zip(words, words[1:], strict=False)]

    def embed(self, texts: list[str]) -> list[Vector]:
        out = []
        for text in texts:
            vec = np.zeros(self.dim, dtype=np.float32)
            for feature in self._features(text):
                h = int.from_bytes(hashlib.blake2b(feature.encode(), digest_size=8).digest(), "big")
                vec[h % self.dim] += 1.0 if (h >> 63) == 0 else -1.0  # a sign bit halves collision bias
            norm = np.linalg.norm(vec)
            out.append(vec / norm if norm else vec)
        return out


class OllamaEmbedder:
    """POST /api/embed on a local Ollama (e.g. nomic-embed-text, Apache-2.0)."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "nomic-embed-text",
        dim: int = 768,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self.dim = dim
        self._http = httpx.Client(base_url=base_url.rstrip("/"), timeout=120.0, transport=transport)

    def embed(self, texts: list[str]) -> list[Vector]:
        response = self._http.post("/api/embed", json={"model": self.model, "input": texts})
        response.raise_for_status()
        return [np.asarray(v, dtype=np.float32) for v in response.json()["embeddings"]]
