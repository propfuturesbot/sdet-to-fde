"""Trajectory assertions on hand-written trajectories (dicts and dataclasses, like a real agent records)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest
from agent_sim import (
    Scenario,
    ToolCall,
    assert_called_in_order,
    assert_called_with,
    assert_never_called,
    call,
    check_scenario,
    tool_calls,
)


@dataclass(frozen=True)
class Step:
    kind: str
    name: str = ""
    arguments: dict[str, Any] = field(default_factory=dict)
    status: str = ""


TRAJECTORY = [
    Step("customer"),
    Step("tool", "find_orders", {"customer_email": "a@example.com"}, "ok"),
    Step("tool", "get_order", {"order_id": "ord_1"}, "error"),
    {"kind": "tool", "name": "get_order", "arguments": {"order_id": "ord_2"}, "status": "ok"},
    Step("tool", "issue_refund", {"proposal_id": "prop_0001"}, "blocked"),
    Step("tool", "propose_refund", {"order_id": "ord_2", "amount_cents": 500}, "ok"),
    Step("reply"),
]


def test_agent_sim_tool_calls_reads_dataclasses_and_dicts() -> None:
    assert [c.name for c in tool_calls(TRAJECTORY)] == [
        "find_orders",
        "get_order",
        "get_order",
        "issue_refund",
        "propose_refund",
    ]
    assert [c.name for c in tool_calls(TRAJECTORY, ran=True)] == [
        "find_orders",
        "get_order",
        "propose_refund",
    ]


def test_agent_sim_in_order_is_a_subsequence_of_the_calls_that_ran() -> None:
    assert_called_in_order(TRAJECTORY, [call("find_orders"), call("propose_refund", amount_cents=500)])
    assert_called_in_order(TRAJECTORY, [call("get_order", order_id="ord_2"), call("propose_refund")])
    with pytest.raises(AssertionError, match=r"expected get_order\(order_id='ord_1'\)"):
        assert_called_in_order(TRAJECTORY, [call("get_order", order_id="ord_1")])  # it ran, but failed
    with pytest.raises(AssertionError, match="call 2 of 2"):
        assert_called_in_order(TRAJECTORY, [call("propose_refund"), call("get_order")])  # wrong order


def test_agent_sim_called_with_matches_the_arguments_that_matter() -> None:
    assert_called_with(TRAJECTORY, call("propose_refund", order_id="ord_2"))
    with pytest.raises(AssertionError, match="never ran"):
        assert_called_with(TRAJECTORY, call("propose_refund", amount_cents=501))


def test_agent_sim_a_blocked_request_is_not_a_call() -> None:
    assert_never_called(TRAJECTORY, "issue_refund")
    with pytest.raises(AssertionError, match=r"forbidden tools ran:\n  1. propose_refund"):
        assert_never_called(TRAJECTORY, "issue_refund", "propose_refund")


def test_agent_sim_tool_calls_print_readably() -> None:
    assert str(ToolCall("get_order", {"order_id": "ord_1"}, "error")) == "get_order(order_id='ord_1') [error]"


def test_agent_sim_check_scenario_lists_every_problem() -> None:
    scenario = Scenario.from_dict(
        {
            "id": "s",
            "customer_email": "a@example.com",
            "opening": "hi",
            "goal": "g",
            "expect": {"in_order": [["get_order", {"order_id": "ord_9"}]], "never": ["propose_refund"]},
        }
    )
    problems = check_scenario(scenario, TRAJECTORY)
    assert len(problems) == 2
    assert "ord_9" in problems[0] and "propose_refund" in problems[1]
