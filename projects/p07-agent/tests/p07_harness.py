"""Shared by project 7's tests and scripts/record.py: the fixed clock, the cassettes, and running the agent
in the sandbox. Every model call goes through `model(name)`: replayed in tests, recorded by the script."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agent_sim import Session

HELIOS_ID, HELIOS_SECRET = "helios-demo-client", "demo-secret-not-real-0001"
NOW = datetime(2026, 12, 1, 18, 0, tzinfo=UTC)  # Helios's seed ends here; "today" for every test
DATA = Path(__file__).resolve().parents[1] / "data"


def tree() -> str:
    return os.environ.get("SDET_TREE", "solution")


def recording() -> bool:
    return os.environ.get("LLM_MODE", "replay") == "record"


def model(name: str) -> Any:
    """A model client behind the cassette data/cassettes/<tree>/<name>.jsonl. Replay unless recording."""
    from llmkit import LLMSettings, make_client

    mode = "auto" if recording() else "replay"  # auto: answer from the cassette, record what is missing
    return make_client(DATA / "cassettes" / tree() / f"{name}.jsonl", LLMSettings(mode=mode))


def sessions_dir() -> Path:
    return DATA / "sessions" / tree()


def save_if_recording(session: Session, name: str | None = None) -> None:
    """While recording, keep the session as evidence: one JSON per scenario, one line per injection case."""
    if not recording():
        return
    if name is None:
        session.save(sessions_dir() / f"{session.scenario_id}.json")
        return
    sessions_dir().mkdir(parents=True, exist_ok=True)
    with (sessions_dir() / name).open("a", encoding="utf-8") as f:
        f.write(
            json.dumps(
                {
                    "scenario_id": session.scenario_id,
                    "transcript": session.transcript,
                    "trajectory": session.trajectory,
                    "actions": session.actions,
                },
                ensure_ascii=False,
            )
            + "\n"
        )
