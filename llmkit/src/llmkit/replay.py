"""Record and replay model calls, so tests are free, fast and deterministic.

Record once against a real model; the answers are saved in a JSONL "cassette" keyed by a hash of the exact
request. Replay returns the saved answer for the same request. A changed prompt is a new request: replay fails
loudly (CassetteMiss) instead of silently calling a model, which is what makes CI trustworthy.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from dataclasses import asdict
from pathlib import Path
from typing import Any, Literal

from llmkit.client import ChatClient, ChatResult, Message

Mode = Literal["replay", "record", "auto"]


class CassetteMiss(LookupError):
    """Replay mode found no recording for this request."""


def request_key(model: str, messages: list[Message], **options: Any) -> str:
    """A stable fingerprint of a request: same inputs, same key (sorted keys make the JSON canonical)."""
    canonical = json.dumps(
        {"model": model, "messages": messages, **options}, sort_keys=True, ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode()).hexdigest()[:24]


class ReplayClient:
    """Wraps a real ChatClient (or none, for pure replay). Same interface, so callers cannot tell."""

    def __init__(
        self, cassette: Path, inner: ChatClient | None = None, mode: Mode = "replay", model: str = ""
    ) -> None:
        self.cassette = cassette
        self.inner = inner
        self.mode = mode
        self.model = inner.model if inner else model
        self._tape: dict[str, dict[str, Any]] = {}
        if cassette.exists():
            for line in cassette.read_text().splitlines():
                if line.strip():
                    entry = json.loads(line)
                    self._tape[entry["key"]] = entry["result"]

    def _record(self, key: str, result: ChatResult) -> None:
        self._tape[key] = asdict(result)
        self.cassette.parent.mkdir(parents=True, exist_ok=True)
        with self.cassette.open("a") as f:
            f.write(json.dumps({"key": key, "result": asdict(result)}, ensure_ascii=False) + "\n")

    def chat(
        self,
        messages: list[Message],
        *,
        temperature: float = 0.0,
        json_mode: bool = False,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResult:
        key = request_key(self.model, messages, temperature=temperature, json_mode=json_mode, tools=tools)
        if key in self._tape and self.mode != "record":
            return ChatResult(**self._tape[key])
        if self.mode == "replay" or self.inner is None:
            raise CassetteMiss(
                f"no recording for request {key} in {self.cassette} (record it with mode='record')"
            )
        result = self.inner.chat(messages, temperature=temperature, json_mode=json_mode, tools=tools)
        self._record(key, result)
        return result

    def stream(self, messages: list[Message], *, temperature: float = 0.0) -> Iterator[str]:
        """Replay a stream as the recorded full answer, cut into word-sized chunks."""
        text = self.chat(messages, temperature=temperature).text
        for word in text.split(" "):
            yield word + " "
