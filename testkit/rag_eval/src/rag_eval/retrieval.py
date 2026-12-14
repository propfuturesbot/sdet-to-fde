"""Retrieval on its own: for each question, did a chunk from a right document come back in the top k?

Hit rate@k = questions with at least one expected source in the top k / questions that have expected sources.
It isolates the retriever: a wrong answer with a hit is the generator's fault; a miss is the retriever's.
Unanswerable questions (no expected source) are left out; refusals are tested separately.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class EvalQuestion:
    id: str
    question: str
    answer: str
    source_slugs: tuple[str, ...]
    type: str


def load_questions(path: Path) -> list[EvalQuestion]:
    return [
        EvalQuestion(q["id"], q["question"], q["answer"], tuple(q["source_slugs"]), q["type"])
        for q in json.loads(path.read_text(encoding="utf-8"))
    ]


@dataclass(frozen=True)
class HitRate:
    k: int
    rate: float
    hits: int
    total: int
    misses: tuple[str, ...]


def hit_rate_at_k(
    questions: Sequence[EvalQuestion], retrieve: Callable[[str, int], Sequence[str]], k: int
) -> HitRate:
    """`retrieve(question, k)` returns the document ids of the top k chunks, best first."""
    scored = [q for q in questions if q.source_slugs]
    misses = tuple(q.id for q in scored if not set(retrieve(q.question, k)[:k]) & set(q.source_slugs))
    hits = len(scored) - len(misses)
    return HitRate(k, hits / len(scored) if scored else 0.0, hits, len(scored), misses)
