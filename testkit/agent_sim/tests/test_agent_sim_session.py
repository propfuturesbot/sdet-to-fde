"""Customers, sessions and replay, with a tiny fake agent: no project code, no model, no network."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agent_sim import (
    STOP,
    Scenario,
    ScriptedClient,
    ScriptedCustomer,
    Session,
    SimulatedCustomer,
    diff_sessions,
    load_scenarios,
    reply,
    run_session,
    tool_call,
)

SCENARIO = Scenario(
    id="refund-two-seats",
    customer_email="a@example.com",
    opening="I want a refund.",
    goal="Get two seats refunded.",
    facts=["Your order id is ord_100303."],
)


class EchoAgent:
    """Looks up whatever order id it is told, and 'refunds' through its sandbox when asked to."""

    def __init__(self, amount: int = 3000) -> None:
        self.trajectory: list[dict[str, Any]] = []
        self.actions: list[dict[str, Any]] = []
        self.amount = amount

    def reply(self, text: str) -> str:
        if "ord_" in text:
            order_id = "ord_" + text.split("ord_")[1][:6]
            self.trajectory.append(
                {"kind": "tool", "name": "get_order", "arguments": {"order_id": order_id}, "status": "ok"}
            )
            self.actions.append(
                {"action": "create_refund", "order_id": order_id, "amount_cents": self.amount}
            )
            return "Refund proposed."
        return "Which order?"


def test_agent_sim_the_simulated_customer_plays_its_part_and_stops() -> None:
    model = ScriptedClient(reply("It is ord_100303."), reply(f"Thanks! {STOP}"))
    customer = SimulatedCustomer(model, SCENARIO)
    agent = EchoAgent()
    session = run_session(SCENARIO.id, agent, customer, sandbox=agent)
    assert [line["speaker"] for line in session.transcript] == ["customer", "agent", "customer", "agent"]
    assert session.customer_messages() == ["I want a refund.", "It is ord_100303."]
    first = model.requests[0]["messages"]
    assert first[0]["role"] == "system" and "Your order id is ord_100303." in first[0]["content"]
    assert [m["role"] for m in first[1:]] == [
        "assistant",
        "user",
    ]  # roles flipped: the customer is "assistant"


def test_agent_sim_the_turn_limit_ends_a_conversation_that_never_ends() -> None:
    customer = ScriptedCustomer(["hi"] * 10)
    agent = EchoAgent()
    session = run_session("loop", agent, customer, sandbox=agent, max_turns=3)
    assert len(session.customer_messages()) == 3


def test_agent_sim_a_saved_session_replays_without_differences(tmp_path: Path) -> None:
    agent = EchoAgent()
    recorded = run_session("s", agent, ScriptedCustomer(["refund", "ord_100303"]), sandbox=agent)
    recorded.save(tmp_path / "s.json")
    loaded = Session.load(tmp_path / "s.json")
    again = EchoAgent()
    replayed = run_session("s", again, ScriptedCustomer(loaded.customer_messages()), sandbox=again)
    assert diff_sessions(loaded, replayed) == []


def test_agent_sim_replay_reports_a_changed_side_effect(tmp_path: Path) -> None:
    before, after = EchoAgent(amount=3000), EchoAgent(amount=7500)
    recorded = run_session("s", before, ScriptedCustomer(["ord_100303"]), sandbox=before)
    changed = run_session("s", after, ScriptedCustomer(recorded.customer_messages()), sandbox=after)
    [problem] = diff_sessions(recorded, changed)
    assert problem.startswith("side effects:") and "7500" in problem


def test_agent_sim_replay_reports_a_changed_tool_call() -> None:
    recorded = Session(
        "s", trajectory=[{"kind": "tool", "name": "get_order", "arguments": {"order_id": "ord_1"}}]
    )
    changed = Session("s", trajectory=[{"kind": "tool", "name": "find_orders", "arguments": {}}])
    assert diff_sessions(recorded, changed) == [
        "tool call 1: recorded get_order(order_id='ord_1'), now find_orders()"
    ]


def test_agent_sim_scenarios_load_from_json(tmp_path: Path) -> None:
    path = tmp_path / "scenarios.json"
    path.write_text(json.dumps([{**SCENARIO.__dict__, "expect": {"never": ["issue_refund"]}}]))
    assert load_scenarios(path)["refund-two-seats"].expect.never == ["issue_refund"]


def test_agent_sim_the_scripted_client_records_requests_and_tools() -> None:
    model = ScriptedClient(reply("", tool_call("get_order", order_id="ord_1")))
    tools = [{"type": "function", "function": {"name": "get_order"}}]
    result = model.chat([{"role": "user", "content": "hi"}], tools=tools)
    assert result.tool_calls[0]["function"]["arguments"] == '{"order_id": "ord_1"}'
    assert model.offered_tools() == {"get_order"}
