"""Shared by the reference solution's tests and fixtures: paths, demo keys, a fake clock, recorded models."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient
from quillfield.api import DEMO_API_KEYS

from llmkit import ChatClient, OpenAICompatibleClient, ReplayClient

ROOT = Path(__file__).resolve().parents[1]
CASSETTES = ROOT / "data" / "cassettes"
GOLDEN = ROOT / "data" / "golden.jsonl"
INBOX = ROOT.parent / "quillfield" / "materials" / "exceptions-inbox.jsonl"
BINDER = ROOT.parent / "quillfield" / "materials" / "exception-codes.csv"
KEY, SPARE_KEY = DEMO_API_KEYS
SMALL, STRONG = "qwen3:1.7b", "qwen3:4b"


class FakeClock:
    """Monotonic seconds that only move when someone sleeps."""

    def __init__(self) -> None:
        self.t = 1_000.0

    def now(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.t += seconds


def recorded_client(model: str) -> ChatClient:
    """Replay only; a missing answer raises CassetteMiss. With CAPSTONE_RECORD=1, missing answers are recorded
    from the model at CAPSTONE_OLLAMA_URL (default http://localhost:11434/v1)."""
    path = CASSETTES / f"{model.replace(':', '-')}.jsonl"
    if os.environ.get("CAPSTONE_RECORD"):
        url = os.environ.get("CAPSTONE_OLLAMA_URL", "http://localhost:11434/v1")
        return ReplayClient(path, OpenAICompatibleClient(url, model, timeout=600), mode="auto")
    return ReplayClient(path, None, "replay", model=model)


System = tuple[TestClient, FakeClock]  # a running Quillfield and the clock it reads
