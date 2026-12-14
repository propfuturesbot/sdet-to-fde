"""A scripted model: it answers with the tool calls and texts you list, in order, and keeps what it was sent.

Most agent tests need no real model. They need a model that asks for one exact tool call, then another, then
answers, so the test can check what the agent does with that: run it, block it, or stop.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any

from llmkit import ChatResult, Message


def tool_call(name: str, call_id: str = "", **arguments: Any) -> dict[str, Any]:
    """One tool call in the OpenAI shape (arguments as a JSON string, as real servers send them)."""
    return {
        "id": call_id or f"call_{name}",
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }


def reply(text: str = "", *calls: dict[str, Any], tokens: int = 100) -> ChatResult:
    """A model answer: text, tool calls, or both. `tokens` is split between input and output."""
    return ChatResult(
        text=text,
        model="scripted",
        input_tokens=tokens // 2,
        output_tokens=tokens - tokens // 2,
        tool_calls=list(calls),
    )


class ScriptedClient:
    """A ChatClient that plays back `script`. Running out of script is a test failure, not a silent answer."""

    model = "scripted"

    def __init__(self, *script: ChatResult) -> None:
        self.script = list(script)
        self.requests: list[dict[str, Any]] = []

    def chat(
        self,
        messages: list[Message],
        *,
        temperature: float = 0.0,
        json_mode: bool = False,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResult:
        self.requests.append({"messages": [dict(m) for m in messages], "tools": tools or []})
        if not self.script:
            raise AssertionError(
                f"the scripted model was called {len(self.requests)} times; the script ran out"
            )
        return self.script.pop(0)

    def stream(self, messages: list[Message], *, temperature: float = 0.0) -> Iterator[str]:
        yield self.chat(messages, temperature=temperature).text

    def offered_tools(self, request: int = -1) -> set[str]:
        """The tool names the agent offered the model in one request (the last one by default)."""
        return {t["function"]["name"] for t in self.requests[request]["tools"]}
