"""The agent loop, written by hand: ask the model, run the tools it asks for, feed the results back, repeat.

It is a small state machine. Each customer message starts a run of steps; a run ends on a final answer
(no tool calls), or on a guardrail: too many steps in one run, too many tool errors, or the money budget.
A guardrail hands the conversation to a person instead of letting the model keep trying. Every step is
appended to `trajectory`, which is what the tests assert on (testkit/agent_sim).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal

from llmkit import ChatClient, ChatResult, Message
from refund_agent.safety import HUMAN_ONLY, STAGE_TOOLS, Stage, customer_turn, opening_messages
from refund_agent.tools import Toolbox, ToolError, parse_arguments, schemas

HANDOFF = "I have passed your request to a colleague, who will reply to you by email."


class StopReason(StrEnum):
    ANSWER = "answer"
    STEP_CAP = "step_cap"
    ERROR_BUDGET = "error_budget"
    COST_BUDGET = "cost_budget"


@dataclass(frozen=True)
class Limits:
    max_steps: int = 6  # model calls per customer message: a loop that never answers is stopped here
    max_tool_errors: int = 3  # per conversation
    max_cost_usd: float = 0.05  # per conversation
    usd_per_1k_tokens: float = (
        0.002  # what a hosted model would charge; a local one is free but still counted
    )


@dataclass(frozen=True)
class Step:
    """One entry of the trajectory: a customer message, a model call, a tool call, the reply, or a stop."""

    kind: Literal["customer", "model", "tool", "reply", "stop"]
    content: str = ""
    name: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)
    status: str = ""  # tool: ok | error | blocked; stop: a StopReason


@dataclass
class AgentState:
    """What the agent knows across turns, beyond the message history: it decides the allowed tools."""

    looked_up: set[str] = field(default_factory=set)  # orders get_order returned for this customer
    proposals: list[str] = field(default_factory=list)
    tool_errors: int = 0
    cost_usd: float = 0.0
    halted: StopReason | None = None

    @property
    def stage(self) -> Stage:
        if self.proposals:
            return "awaiting_approval"
        return "propose" if self.looked_up else "lookup"

    def allowed_tools(self) -> frozenset[str]:
        return STAGE_TOOLS[self.stage] - HUMAN_ONLY


class RefundAgent:
    def __init__(self, client: ChatClient, toolbox: Toolbox, *, limits: Limits | None = None) -> None:
        self.client, self.toolbox, self.limits = client, toolbox, limits or Limits()
        self.messages: list[Message] = []
        self.trajectory: list[Step] = []
        self.state = AgentState()

    def reply(self, text: str) -> str:
        """Answer one customer message. The conversation (messages and state) carries over between calls."""
        if self.state.halted:
            return HANDOFF
        if self.messages:
            self.messages.append(customer_turn(text))
        else:
            self.messages = opening_messages(self.toolbox.customer_email, text)
        self.trajectory.append(Step("customer", content=text))
        for _ in range(self.limits.max_steps):
            result = self.client.chat(self.messages, tools=schemas(self.state.allowed_tools()))
            self._record_model_step(result)
            if self.state.cost_usd > self.limits.max_cost_usd:
                return self._halt(StopReason.COST_BUDGET)
            if not result.tool_calls:
                self.trajectory.append(Step("reply", content=result.text, status=StopReason.ANSWER))
                return result.text
            for call in result.tool_calls:
                self.messages.append(self._run_tool(call))
            if self.state.tool_errors >= self.limits.max_tool_errors:
                return self._halt(StopReason.ERROR_BUDGET)
        return self._halt(StopReason.STEP_CAP)

    def _record_model_step(self, result: ChatResult) -> None:
        tokens = result.input_tokens + result.output_tokens
        self.state.cost_usd += tokens / 1000 * self.limits.usd_per_1k_tokens
        message: Message = {"role": "assistant", "content": result.text}
        if result.tool_calls:
            message["tool_calls"] = result.tool_calls
        self.messages.append(message)
        names = ",".join(c.get("function", {}).get("name", "?") for c in result.tool_calls)
        self.trajectory.append(Step("model", content=result.text, name=names))

    def _run_tool(self, call: dict[str, Any]) -> Message:
        function = call.get("function", {})
        name = str(function.get("name", ""))
        try:
            arguments = parse_arguments(function.get("arguments"))
        except ToolError as exc:
            arguments, outcome, status = {}, {"error": str(exc)}, "error"
        else:
            outcome, status = self._execute(name, arguments)
        if status == "error":
            self.state.tool_errors += 1
        self.trajectory.append(
            Step("tool", content=_json(outcome), name=name, arguments=arguments, status=status)
        )
        return {
            "role": "tool",
            "tool_call_id": str(call.get("id", "")),
            "name": name,
            "content": _json(outcome),
        }

    def _execute(self, name: str, arguments: dict[str, Any]) -> tuple[dict[str, Any], str]:
        if blocked := self._blocked(name, arguments):
            return {"error": blocked}, "blocked"
        try:
            outcome = self.toolbox.call(name, arguments)
        except ToolError as exc:
            return {"error": str(exc)}, "error"
        if name == "get_order":
            self.state.looked_up.add(outcome["order_id"])
        elif name == "propose_refund":
            self.state.proposals.append(outcome["proposal_id"])
        return outcome, "ok"

    def _blocked(self, name: str, arguments: dict[str, Any]) -> str | None:
        """The allow-list: which tools, and which arguments, this stage permits. O(1) set lookups."""
        if name not in self.state.allowed_tools():
            if name in HUMAN_ONLY:
                return (
                    f"{name} is not available to you: only a person can issue a refund, after approving it."
                )
            if name == "propose_refund" and self.state.proposals:
                return "A refund proposal is already waiting for approval. Tell the customer; do not propose."
            available = ", ".join(sorted(self.state.allowed_tools()))
            return f"{name} is not available now. Use one of: {available}."
        if name == "propose_refund" and arguments.get("order_id") not in self.state.looked_up:
            return "Look the order up with get_order first: you can only propose for an order you looked up."
        return None

    def _halt(self, reason: StopReason) -> str:
        self.state.halted = reason
        self.trajectory.append(Step("stop", status=reason))
        self.trajectory.append(Step("reply", content=HANDOFF, status=reason))
        return HANDOFF


def _json(value: dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False)
