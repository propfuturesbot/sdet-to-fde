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
- If the sources do not answer the question, reply with exactly: I don't know
- Policies change over time. Sources are listed newest first. When two sources give different facts (days, \
prices, plans), the newer one is correct: answer with it, and add one sentence saying that an older document \
says otherwise and is out of date.
- Answer in at most four sentences. Do not add anything the sources do not say."""

_CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
_DONT_KNOW = re.compile(r"\bi don.t know\b", re.IGNORECASE)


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
    """Newest document first (by updated date, then version); equal dates keep their retrieval order
    (sorted is stable). With the dates shown in the prompt, this lets the newer of two conflicting documents
    win: the 2026 refund policy, not the 2025 article it replaced."""
    return sorted(hits, key=lambda c: (c.updated_at, c.version), reverse=True)


def source_header(n: int, chunk: Chunk, newer: int | None) -> str:
    section = f", section {chunk.section!r}" if chunk.section else ""
    header = f"[{n}] {chunk.title}{section} (updated {chunk.updated_at:%Y-%m-%d}, version {chunk.version})"
    if newer is not None:
        header += f" OLDER than [{newer}] on the same topic: where they disagree, [{newer}] is right"
    return header


def newer_source(chunk: Chunk, sources: Sequence[Chunk]) -> int | None:
    """The number of the first source from a different document in the same category, updated later."""
    for n, other in enumerate(sources, start=1):
        if (
            other.doc_slug != chunk.doc_slug
            and other.category == chunk.category
            and other.updated_at > chunk.updated_at
        ):
            return n
    return None


def build_messages(question: str, sources: Sequence[Chunk]) -> list[Message]:
    blocks = [
        f"{source_header(n, c, newer_source(c, sources))}\n{c.text}" for n, c in enumerate(sources, start=1)
    ]
    user = "Sources:\n\n" + "\n\n".join(blocks) + f"\n\nQuestion: {question}"
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def parse_citations(text: str, n_sources: int) -> list[int]:
    """Source numbers cited in `text` ([2], [1][3], [1, 3]), first appearance order, only 1..n_sources:
    a citation to a source that was never given is a hallucination, not support."""
    found = (int(n) for group in _CITATION.findall(text) for n in group.split(","))
    return list(dict.fromkeys(n for n in found if 1 <= n <= n_sources))


def answer_question(question: str, retrieval: Retrieval, client: ChatClient, min_similarity: float) -> Answer:
    if not retrieval.hits or retrieval.best_similarity < min_similarity:
        return Answer(REFUSAL, [], [], refused=True, reason="nothing relevant was retrieved")
    sources = order_sources([hit.chunk for hit in retrieval.hits])
    text = client.chat(build_messages(question, sources)).text.strip()
    cited = parse_citations(text, len(sources))
    if _DONT_KNOW.search(text.replace("’", "'")):
        return Answer(REFUSAL, [], [], refused=True, reason="the model found no answer in the sources")
    if not cited:
        return Answer(REFUSAL, [], [], refused=True, reason="the answer cited no source")
    return Answer(text, sources, cited, refused=False)
