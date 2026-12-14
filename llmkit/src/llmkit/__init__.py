"""llmkit: the course's small LLM layer.

One client for a local model (Ollama) or any OpenAI-compatible API, streaming, structured output validated
with Pydantic, record/replay for free deterministic tests, and embeddings."""

from llmkit.client import ChatClient, ChatResult, LLMError, Message, OpenAICompatibleClient, strip_thinking
from llmkit.embed import Embedder, HashingEmbedder, OllamaEmbedder, cosine
from llmkit.replay import CassetteMiss, ReplayClient
from llmkit.settings import LLMSettings, make_client
from llmkit.structured import StructuredOutputError, complete_json

__all__ = [
    "CassetteMiss",
    "ChatClient",
    "ChatResult",
    "Embedder",
    "HashingEmbedder",
    "LLMError",
    "LLMSettings",
    "Message",
    "OllamaEmbedder",
    "OpenAICompatibleClient",
    "ReplayClient",
    "StructuredOutputError",
    "complete_json",
    "cosine",
    "make_client",
    "strip_thinking",
]
