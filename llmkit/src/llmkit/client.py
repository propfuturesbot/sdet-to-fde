"""Chat with a language model over the OpenAI-compatible HTTP API (Ollama, vLLM, most hosted providers).

One small interface, `ChatClient`, so the rest of the course never cares which model or vendor answers: a real
client, a recorded one (replay.py) and a fake one in tests are interchangeable (dependency inversion).
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol, TypedDict

import httpx

Role = Literal["system", "user", "assistant", "tool"]


class Message(TypedDict, total=False):
    role: Role
    content: str
    tool_calls: list[dict[str, Any]]
    tool_call_id: str
    name: str


@dataclass(frozen=True)
class ChatResult:
    """One answer plus what it cost: tokens in and out, and how long it took."""

    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    tool_calls: list[dict[str, Any]] = field(default_factory=list)


class LLMError(RuntimeError):
    """The model endpoint failed or answered something we cannot use."""


class ChatClient(Protocol):
    model: str

    def chat(
        self,
        messages: list[Message],
        *,
        temperature: float = 0.0,
        json_mode: bool = False,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResult: ...

    def stream(self, messages: list[Message], *, temperature: float = 0.0) -> Iterator[str]: ...


_THINK = re.compile(r"<think>.*?</think>\s*", re.DOTALL)


def strip_thinking(text: str) -> str:
    """Reasoning models (Qwen3 and others) may write scratch work in <think>…</think>. Keep the answer."""
    return _THINK.sub("", text).strip()


class OpenAICompatibleClient:
    """POST /chat/completions. `transport` is injectable so tests never touch the network."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "local",
        *,
        timeout: float = 120.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.model = model
        self._http = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
            transport=transport,
        )

    def _body(self, messages: list[Message], temperature: float, **extra: Any) -> dict[str, Any]:
        return {"model": self.model, "messages": messages, "temperature": temperature, **extra}

    def chat(
        self,
        messages: list[Message],
        *,
        temperature: float = 0.0,
        json_mode: bool = False,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResult:
        extra: dict[str, Any] = {}
        if json_mode:
            extra["response_format"] = {"type": "json_object"}
        if tools:
            extra["tools"] = tools
        started = time.perf_counter()
        try:
            response = self._http.post("/chat/completions", json=self._body(messages, temperature, **extra))
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise LLMError(f"model call failed: {exc}") from exc
        data = response.json()
        choice = data["choices"][0]["message"]
        usage = data.get("usage") or {}
        return ChatResult(
            text=strip_thinking(choice.get("content") or ""),
            model=data.get("model", self.model),
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            latency_ms=(time.perf_counter() - started) * 1000,
            tool_calls=choice.get("tool_calls") or [],
        )

    def stream(self, messages: list[Message], *, temperature: float = 0.0) -> Iterator[str]:
        """Yield text as it is generated (server-sent events: one `data: {json}` line per chunk)."""
        body = self._body(messages, temperature, stream=True)
        in_think = False
        with self._http.stream("POST", "/chat/completions", json=body) as response:
            if response.status_code >= 400:
                raise LLMError(f"model call failed with {response.status_code}")
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                payload = line.removeprefix("data:").strip()
                if payload == "[DONE]":
                    break
                delta = json.loads(payload)["choices"][0].get("delta", {}).get("content") or ""
                # Hide a reasoning model's <think> section from the user while it streams.
                if "<think>" in delta:
                    in_think = True
                if in_think:
                    if "</think>" in delta:
                        in_think = False
                        delta = delta.split("</think>", 1)[1]
                    else:
                        continue
                if delta:
                    yield delta
