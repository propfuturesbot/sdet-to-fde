"""Which model to use, read from the environment. The default is a free local model through Ollama."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

from llmkit.client import ChatClient, OpenAICompatibleClient
from llmkit.replay import Mode, ReplayClient


class LLMSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LLM_", env_file=".env", extra="ignore")

    base_url: str = "http://localhost:11434/v1"
    api_key: str = "local"
    model: str = "qwen3:4b"
    mode: Mode | None = None  # replay | record | auto; None = talk to the model directly


def make_client(cassette: Path | None = None, settings: LLMSettings | None = None) -> ChatClient:
    """The client the projects use: a real model, optionally behind a cassette."""
    s = settings or LLMSettings()
    if cassette is not None and s.mode == "replay":
        return ReplayClient(cassette, None, "replay", model=s.model)
    real = OpenAICompatibleClient(s.base_url, s.model, s.api_key)
    return ReplayClient(cassette, real, s.mode) if cassette is not None and s.mode else real
