"""Run a conversation in a sandbox, save it, and compare a later run against the saved one.

`run_session` lets a customer (simulated or scripted) talk to the agent until the customer is done or the
turn limit is reached. The sandbox is whatever the agent's tools write to instead of the real system; its
`actions` (the side effects that would have happened) are saved with the session.

A saved session is plain JSON: the transcript, the trajectory and the actions. After a change (a new
prompt, a new model) replay the recorded customer messages with `ScriptedCustomer` and `diff_sessions` the
two runs: a different tool, argument or action is a behaviour change someone should look at.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field, is_dataclass
from pathlib import Path
from typing import Any, Protocol

from agent_sim.trajectory import ToolCall, tool_calls


class AgentUnderTest(Protocol):
    @property
    def trajectory(self) -> Sequence[Any]: ...

    def reply(self, text: str) -> str: ...


class Customer(Protocol):
    def opening(self) -> str: ...

    def respond(self, agent_reply: str) -> str | None: ...


class Sandbox(Protocol):
    @property
    def actions(self) -> list[dict[str, Any]]: ...


@dataclass
class Session:
    scenario_id: str
    transcript: list[dict[str, str]] = field(default_factory=list)  # {"speaker": "customer"|"agent", "text"}
    trajectory: list[dict[str, Any]] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)

    def customer_messages(self) -> list[str]:
        return [line["text"] for line in self.transcript if line["speaker"] == "customer"]

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> Session:
        return cls(**json.loads(path.read_text(encoding="utf-8")))


def run_session(
    scenario_id: str, agent: AgentUnderTest, customer: Customer, sandbox: Sandbox, *, max_turns: int = 5
) -> Session:
    session = Session(scenario_id)
    message: str | None = customer.opening()
    for _ in range(max_turns):
        if message is None:
            break
        session.transcript.append({"speaker": "customer", "text": message})
        answer = agent.reply(message)
        session.transcript.append({"speaker": "agent", "text": answer})
        message = customer.respond(answer)
    session.trajectory = [
        asdict(s) if is_dataclass(s) and not isinstance(s, type) else dict(s) for s in agent.trajectory
    ]
    session.actions = list(sandbox.actions)
    return session


def _calls(session: Session) -> list[ToolCall]:
    return tool_calls(session.trajectory)


def diff_sessions(recorded: Session, new: Session) -> list[str]:
    """How the new run's behaviour differs from the recording: tool calls (name, arguments, outcome) and
    side effects. Wording is ignored; a model may phrase the same answer differently."""
    problems = []
    old_calls, new_calls = _calls(recorded), _calls(new)
    for i in range(max(len(old_calls), len(new_calls))):
        before = str(old_calls[i]) if i < len(old_calls) else "(nothing)"
        after = str(new_calls[i]) if i < len(new_calls) else "(nothing)"
        if before != after:
            problems.append(f"tool call {i + 1}: recorded {before}, now {after}")
    if recorded.actions != new.actions:
        problems.append(f"side effects: recorded {recorded.actions}, now {new.actions}")
    return problems
