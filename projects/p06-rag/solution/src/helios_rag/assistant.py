"""Wiring: settings from the environment, the corpus, the knowledge base and the model, in one place.

Two embedders. `OllamaEmbedder` (nomic-embed-text) is a neural model: questions and chunks that mean the same
thing land close together even with no words in common. `HashingEmbedder` only hashes words, so it matches
shared vocabulary and nothing more; it is free and instant, which is what offline unit tests need. The real
app always uses nomic through `CachedEmbedder`, so replay (tests, CI) gets the very same vectors from disk.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from helios.help_centre.corpus import ARTICLES_DIR, FILES_DIR, PDF_FILES

from helios_rag.answer import Answer, answer_question
from helios_rag.embeddings import CachedEmbedder
from helios_rag.index import InMemoryIndex
from helios_rag.parse import Document, load_corpus
from helios_rag.retrieve import KnowledgeBase
from llmkit import ChatClient, LLMSettings, OllamaEmbedder, ReplayClient, make_client

DATA = Path(__file__).resolve().parents[3] / "data"
ANSWERS_CASSETTE = DATA / "cassettes" / "answers.jsonl"
EMBED_CACHE = DATA / "embeddings" / "nomic-embed-text.npz"
# nomic-embed-text was trained with these task prefixes; leaving them out measurably lowers the hit rate.
NOMIC_PREFIXES = ("search_document: ", "search_query: ")


@dataclass(frozen=True)
class Settings:
    helios_url: str = "http://localhost:8000"
    ollama_url: str = "http://localhost:11434"
    min_similarity: float = 0.62
    """Below this best cosine similarity nothing in the help centre is about the question. Measured with
    nomic-embed-text: off-topic questions score 0.49-0.59, the lowest answerable eval question 0.67."""
    top_k: int = 5
    replay: bool = False

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            helios_url=os.environ.get("P06_HELIOS_URL", cls.helios_url).rstrip("/"),
            ollama_url=os.environ.get("P06_OLLAMA_URL", cls.ollama_url),
            min_similarity=float(os.environ.get("P06_MIN_SIMILARITY", cls.min_similarity)),
            top_k=int(os.environ.get("P06_TOP_K", cls.top_k)),
            replay=LLMSettings().mode == "replay",
        )


@dataclass
class Assistant:
    kb: KnowledgeBase
    client: ChatClient
    min_similarity: float
    top_k: int = 5

    def ask(self, question: str, role: str = "agent") -> Answer:
        retrieval = self.kb.search(question, role, self.top_k)
        return answer_question(question, retrieval, self.client, self.min_similarity)


@cache
def help_centre() -> tuple[Document, ...]:
    """Helios's public help centre plus this project's internal agent-only articles."""
    pdfs = {FILES_DIR / f"{name}.pdf": title for name, (title, _) in PDF_FILES.items()}
    return tuple(load_corpus(ARTICLES_DIR, pdfs, [DATA / "internal"]))


def nomic_knowledge_base(settings: Settings) -> KnowledgeBase:
    inner = None if settings.replay else OllamaEmbedder(settings.ollama_url, "nomic-embed-text")
    embedder = CachedEmbedder(EMBED_CACHE, inner)
    kb = KnowledgeBase(
        embedder, InMemoryIndex(), doc_prefix=NOMIC_PREFIXES[0], query_prefix=NOMIC_PREFIXES[1]
    )
    kb.sync(help_centre())
    embedder.save()
    return kb


def build_assistant(settings: Settings | None = None) -> Assistant:
    """The real assistant; with `replay` it runs from the committed cassette and embedding cache only."""
    s = settings or Settings.from_env()
    llm = LLMSettings()
    client = (
        ReplayClient(ANSWERS_CASSETTE, None, "replay", model=llm.model)
        if s.replay
        else make_client(ANSWERS_CASSETTE, llm)
    )
    return Assistant(nomic_knowledge_base(s), client, s.min_similarity, s.top_k)
