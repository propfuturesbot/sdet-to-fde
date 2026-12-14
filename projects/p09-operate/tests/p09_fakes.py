"""Fake models for unit tests: scripted tags, a drafter that writes whose account it was given, and a model
that proves calls run at the same time (a barrier), with no sleeps and no timing to get wrong."""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Iterator
from typing import Any

from helios_ops.assistant import Account

from llmkit import ChatResult, LLMError, Message

ACCOUNTS = {
    "acc_0001": Account("acc_0001", "business", 1),
    "acc_0002": Account("acc_0002", "starter", 24),
    "acc_0003": Account("acc_0003", "team", 8),
    "acc_0004": Account("acc_0004", "starter", 24, refund_window_days=14),
    "acc_0005": Account("acc_0005", "business", 1),
}
_ACCOUNT = re.compile(r"account: (acc_\d+), plan (\w+)")


class ScriptedTagger:
    def __init__(self, model: str, label: str, confidence: float, *, text: str | None = None) -> None:
        self.model = model
        self.text = text or json.dumps({"label": label, "confidence": confidence})
        self.calls = 0

    def chat(self, messages: list[Message], **_: Any) -> ChatResult:
        self.calls += 1
        return ChatResult(self.text, self.model, input_tokens=600, output_tokens=300, latency_ms=1200.0)

    def stream(self, messages: list[Message], **_: Any) -> Iterator[str]:
        yield self.chat(messages).text


class EchoDrafter:
    """Writes a draft naming the account its prompt was about: a draft served to the wrong customer shows."""

    def __init__(self, model: str = "qwen3:4b") -> None:
        self.model = model
        self.seen: list[list[Message]] = []

    def _text(self, messages: list[Message]) -> str:
        m = _ACCOUNT.search(str(messages[0].get("content", "")))
        assert m, "the draft prompt must name the account"
        return f"Draft for {m[1]} on the {m[2]} plan: {messages[-1].get('content')}"

    def chat(self, messages: list[Message], **_: Any) -> ChatResult:
        self.seen.append(messages)
        return ChatResult(
            self._text(messages), self.model, input_tokens=150, output_tokens=80, latency_ms=900.0
        )

    def stream(self, messages: list[Message], **_: Any) -> Iterator[str]:
        self.seen.append(messages)
        for word in self._text(messages).split(" "):
            yield word + " "


class BarrierModel(EchoDrafter):
    """Every call waits until `parties` calls are inside the model at once, then they all go on. If the code
    under test lets only one call in at a time, the barrier times out instead: a deterministic failure, never
    a slow pass. `peak` records the most calls seen inside at the same time."""

    def __init__(self, parties: int, timeout_s: float = 2.0) -> None:
        super().__init__()
        self.barrier = threading.Barrier(parties, timeout=timeout_s)
        self._lock = threading.Lock()
        self.inside = 0
        self.peak = 0

    def _wait(self) -> None:
        with self._lock:
            self.inside += 1
            self.peak = max(self.peak, self.inside)
        try:
            self.barrier.wait()
        except threading.BrokenBarrierError as exc:
            raise LLMError(f"only {self.peak} call(s) ever ran at once") from exc
        finally:
            with self._lock:
                self.inside -= 1

    def chat(self, messages: list[Message], **opts: Any) -> ChatResult:
        self._wait()
        return super().chat(messages, **opts)

    def stream(self, messages: list[Message], **opts: Any) -> Iterator[str]:
        self._wait()
        yield from super().stream(messages, **opts)


class BrokenModel(EchoDrafter):
    def chat(self, messages: list[Message], **_: Any) -> ChatResult:
        raise LLMError("connection refused")

    def stream(self, messages: list[Message], **_: Any) -> Iterator[str]:
        yield "Thanks "
        raise LLMError("connection reset")
