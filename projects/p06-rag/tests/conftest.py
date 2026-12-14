"""Shared test setup: pick the tree under test; build the knowledge bases once per session; a fake model."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest
from _tree import use_tree


@pytest.hookimpl(trylast=True)
def pytest_configure(config: pytest.Config) -> None:
    """Put the chosen tree on sys.path. trylast, because the root conftest turns --tree into SDET_TREE first
    (calling use_tree at import time would run too early when pytest is pointed at this folder)."""
    use_tree(__file__)
    config.addinivalue_line("markers", "browser: drives a real browser (needs `playwright install chromium`)")


@dataclass
class FakeChat:
    """A ChatClient that answers with fixed text and remembers what it was asked."""

    reply: str = "The answer [1]."
    model: str = "fake"
    calls: list[list[Any]] = field(default_factory=list)

    def chat(self, messages: list[Any], **_: Any) -> Any:
        from llmkit import ChatResult

        self.calls.append(messages)
        return ChatResult(text=self.reply, model=self.model)

    def stream(self, messages: list[Any], **_: Any) -> Iterator[str]:
        yield self.chat(messages).text


@pytest.fixture
def fake_chat() -> FakeChat:
    return FakeChat()


@pytest.fixture(scope="session")
def corpus() -> Any:
    from helios_rag.assistant import help_centre

    return help_centre()


@pytest.fixture(scope="session")
def docs(corpus: Any) -> dict[str, Any]:
    return {doc.slug: doc for doc in corpus}


@pytest.fixture(scope="session")
def hashing_kb(corpus: Any) -> Any:
    """The whole help centre indexed with the offline HashingEmbedder: no model, no cache."""
    from helios_rag.index import InMemoryIndex
    from helios_rag.retrieve import KnowledgeBase

    from llmkit import HashingEmbedder

    kb = KnowledgeBase(HashingEmbedder(), InMemoryIndex())
    kb.sync(corpus)
    return kb


@pytest.fixture(scope="session")
def assistant() -> Any:
    """The real assistant in replay: nomic-embed-text vectors and qwen3:4b answers, both from disk."""
    from helios_rag.assistant import Settings, build_assistant

    return build_assistant(Settings(replay=True))
