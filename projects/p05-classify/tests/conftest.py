"""Shared test setup: pick the tree under test, and build model clients that replay recorded answers.

Tests never call a model. Every model answer they need is in tests/cassettes/*.jsonl, recorded once against a
real local model (Ollama). To record missing answers: `projects/p05-classify/scripts/record.sh`.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import pytest
from _tree import use_tree

from llmkit import ChatClient, OpenAICompatibleClient, ReplayClient

CASSETTES = Path(__file__).parent / "cassettes"
GOLDEN = Path(__file__).resolve().parents[1] / "data" / "golden.jsonl"
SMALL, STRONG = "qwen3:1.7b", "qwen3:4b"


@pytest.hookimpl(trylast=True)
def pytest_configure(config: pytest.Config) -> None:
    """Put the chosen tree on sys.path. trylast, because the root conftest turns --tree into SDET_TREE first
    (calling use_tree at import time would run too early when pytest is pointed at this folder)."""
    use_tree(__file__)


def recorded_client(cassette: str, model: str) -> ChatClient:
    """Replay only (a missing answer raises CassetteMiss). With P05_RECORD=1, missing answers are recorded
    from the model at P05_OLLAMA_URL (default http://localhost:11434/v1) and appended to the cassette."""
    path = CASSETTES / cassette
    if os.environ.get("P05_RECORD"):
        url = os.environ.get("P05_OLLAMA_URL", "http://localhost:11434/v1")
        return ReplayClient(path, OpenAICompatibleClient(url, model, timeout=600), mode="auto")
    return ReplayClient(path, None, "replay", model=model)


@pytest.fixture(scope="session")
def recorded() -> Callable[[str, str], ChatClient]:
    return recorded_client


@pytest.fixture(scope="session")
def golden_path() -> Path:
    return GOLDEN
