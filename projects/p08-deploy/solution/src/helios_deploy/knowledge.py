"""The project 6 assistant, built from the documents in storage instead of the Helios package.

Project 6 read the help centre straight from disk. Deployed, the documents come from the customer's bucket:
`articles/*.html`, `internal/*.html` and `files/*.pdf`. A PDF's title is read from its own metadata, so the
bucket is all the service needs.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import pdfplumber
from helios_rag.answer import Answer, answer_question
from helios_rag.embeddings import CachedEmbedder
from helios_rag.index import InMemoryIndex
from helios_rag.parse import Document, load_corpus
from helios_rag.retrieve import KnowledgeBase

from helios_deploy.config import Settings
from llmkit import ChatClient, OllamaEmbedder, OpenAICompatibleClient, ReplayClient

# nomic-embed-text's task prefixes, exactly as project 6 indexed with them (the cached vectors depend on it).
NOMIC_PREFIXES = ("search_document: ", "search_query: ")


class Answerer(Protocol):
    def ask(self, question: str, role: str) -> Answer: ...


@dataclass
class Assistant:
    kb: KnowledgeBase
    client: ChatClient
    min_similarity: float
    top_k: int

    def ask(self, question: str, role: str) -> Answer:
        return answer_question(
            question, self.kb.search(question, role, self.top_k), self.client, self.min_similarity
        )


def pdf_title(path: Path) -> str:
    with pdfplumber.open(path) as pdf:
        return str(pdf.metadata.get("Title") or path.stem)


def load_documents(root: Path) -> list[Document]:
    pdfs = {path: pdf_title(path) for path in sorted((root / "files").glob("*.pdf"))}
    return load_corpus(root / "articles", pdfs, [root / "internal"])


def build_assistant(settings: Settings, docs: list[Document]) -> Assistant:
    """Replay: answers and vectors from the recordings in the image (no model anywhere). Live: the model and
    the embedder at the configured endpoints, reached through the customer's egress proxy."""
    replay = settings.llm_mode == "replay"
    cassette = settings.data_dir / "cassettes" / "answers.jsonl"
    client: ChatClient = (
        ReplayClient(cassette, None, "replay", model=settings.llm_model)
        if replay
        else OpenAICompatibleClient(settings.llm_base_url, settings.llm_model, settings.llm_api_key)
    )
    inner = None if replay else OllamaEmbedder(settings.embed_url, "nomic-embed-text")
    embedder = CachedEmbedder(settings.data_dir / "embeddings" / "nomic-embed-text.npz", inner)
    kb = KnowledgeBase(
        embedder, InMemoryIndex(), doc_prefix=NOMIC_PREFIXES[0], query_prefix=NOMIC_PREFIXES[1]
    )
    kb.sync(docs)
    return Assistant(kb, client, settings.min_similarity, settings.top_k)
