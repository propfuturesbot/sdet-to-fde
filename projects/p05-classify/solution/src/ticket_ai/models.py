"""Which models answer, read from the environment, optionally behind a record/replay cassette.

LLM_BASE_URL, LLM_API_KEY and LLM_MODE come from llmkit's settings (LLM_MODE=replay|record|auto; unset talks
to the model directly). P05_SMALL_MODEL tags; P05_STRONG_MODEL takes escalations and writes summaries.
"""

from __future__ import annotations

import os
from pathlib import Path

from llmkit import ChatClient, LLMSettings, make_client

PROJECT = Path(__file__).resolve().parents[3]
CASSETTES = PROJECT / "tests" / "cassettes"


def small_model() -> str:
    return os.environ.get("P05_SMALL_MODEL", "qwen3:1.7b")


def strong_model() -> str:
    return os.environ.get("P05_STRONG_MODEL", "qwen3:4b")


def client_for(model: str, cassette: Path | None = None) -> ChatClient:
    return make_client(cassette, LLMSettings().model_copy(update={"model": model}))
