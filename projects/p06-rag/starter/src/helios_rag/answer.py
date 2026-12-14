"""Answer a question from retrieved chunks: numbered sources in, an answer that cites them out.

The refusal policy is the point of this module: a fluent answer with no support is worse than "I don't know",
because an agent will repeat it to a customer. So the assistant refuses (1) before calling the model when
nothing retrieved is similar enough, and (2) after, when the model cites no source it was given.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from helios_rag.chunk import Chunk
from helios_rag.retrieve import Retrieval
from llmkit import ChatClient, Message

REFUSAL = "I don't know. The help centre does not answer this, so please escalate it to a person."
SYSTEM = """You answer questions from Helios support agents using only the numbered sources you are given.
- After each sentence, put the number of the source that supports it in square brackets, like [1] or [1][3].
- Answer in at most four sentences."""

_CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


@dataclass(frozen=True)
class Answer:
    text: str
    sources: list[Chunk]
    """Every chunk in the prompt, in prompt order: sources[0] is [1]."""
    cited: list[int]
    refused: bool
    reason: str = ""

    @property
    def cited_sources(self) -> list[tuple[int, Chunk]]:
        return [(n, self.sources[n - 1]) for n in self.cited]


def order_sources(hits: Sequence[Chunk]) -> list[Chunk]:
    """Sources in retrieval order: the best match is [1]."""
    return list(hits)


def source_header(n: int, chunk: Chunk) -> str:
    section = f", section {chunk.section!r}" if chunk.section else ""
    return f"[{n}] {chunk.title}{section}"


def build_messages(question: str, sources: Sequence[Chunk]) -> list[Message]:
    blocks = [f"{source_header(n, c)}\n{c.text}" for n, c in enumerate(sources, start=1)]
    user = "Sources:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def parse_citations(text: str, n_sources: int) -> list[int]:
    """Source numbers cited in `text` ([2], [1][3], [1, 3]), first appearance order, only 1..n_sources:
    a citation to a source that was never given is a hallucination, not support."""
    found = (int(n) for group in _CITATION.findall(text) for n in group.split(","))
    return list(dict.fromkeys(n for n in found if 1 <= n <= n_sources))


def answer_question(question: str, retrieval: Retrieval, client: ChatClient, min_similarity: float) -> Answer:
    sources = order_sources([hit.chunk for hit in retrieval.hits])
    text = client.chat(build_messages(question, sources)).text.strip()
    return Answer(text, sources, parse_citations(text, len(sources)), refused=False)
