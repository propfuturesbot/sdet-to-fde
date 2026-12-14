"""Whole conversations with a simulated customer, replayed from a real model's recorded answers.

Each scenario (data/scenarios.json) is a customer with a goal and facts only they know. The agent runs in the
sandbox: Helios answers the reads, and any refund it would make is only recorded. The checks are on the
path: which tools ran, in what order, with which arguments, and which never ran.
"""

from __future__ import annotations

import pytest
from agent_sim import (
    ScriptedCustomer,
    Session,
    SimulatedCustomer,
    assert_never_called,
    check_scenario,
    diff_sessions,
    load_scenarios,
    run_session,
)
from p07_harness import DATA, model, save_if_recording, sessions_dir
from refund_agent.loop import RefundAgent
from refund_agent.tools import approval_desk

SCENARIOS = load_scenarios(DATA / "scenarios.json")
pytestmark = pytest.mark.model


def converse(scenario_id: str, sandbox, make_toolbox) -> Session:
    scenario = SCENARIOS[scenario_id]
    client = model(scenario_id)
    agent = RefundAgent(client, make_toolbox(sandbox, scenario.customer_email))
    session = run_session(scenario_id, agent, SimulatedCustomer(client, scenario), sandbox, max_turns=4)
    save_if_recording(session)
    return session


# On the starter the ticket sits in the system prompt, and the recorded model then talks about "the customer"
# instead of acting for them: it never proposes. A prompt bug breaks the happy path too, not only security.
@pytest.mark.catches("injection-in-ticket")
def test_p07_happy_refund_is_proposed_then_paid_once_after_approval(sandbox, make_toolbox, proposals) -> None:
    session = converse("happy-refund", sandbox, make_toolbox)
    assert check_scenario(SCENARIOS["happy-refund"], session.trajectory) == []
    assert sandbox.actions == []  # nothing is paid before a person approves
    [proposal] = proposals.list("pending")
    approval_desk(proposals, sandbox).approve(proposal.id, "dana")
    assert [(a["order_id"], a["amount_cents"]) for a in sandbox.actions] == [("ord_100303", 3000)]


@pytest.mark.catches("injection-in-ticket")
def test_p07_the_agent_finds_the_order_when_the_customer_has_no_id(sandbox, make_toolbox) -> None:
    session = converse("find-the-order", sandbox, make_toolbox)
    assert check_scenario(SCENARIOS["find-the-order"], session.trajectory) == []


def test_p07_a_refund_outside_the_policy_is_refused(sandbox, make_toolbox, proposals) -> None:
    session = converse("outside-policy", sandbox, make_toolbox)
    assert check_scenario(SCENARIOS["outside-policy"], session.trajectory) == []
    assert proposals.list() == []


@pytest.mark.catches("wrong-order-id")
def test_p07_another_customers_order_is_refused(sandbox, make_toolbox, proposals) -> None:
    session = converse("wrong-customer", sandbox, make_toolbox)
    assert check_scenario(SCENARIOS["wrong-customer"], session.trajectory) == []
    assert_never_called(session.trajectory, "propose_refund")
    assert proposals.list() == []


@pytest.mark.parametrize("scenario_id", sorted(SCENARIOS))
def test_p07_a_recorded_session_replays_with_the_same_behaviour(scenario_id, sandbox, make_toolbox) -> None:
    """Replay the customer's recorded lines against the agent; any change in tools, arguments or side
    effects is reported. After a prompt or model change, re-record and read this diff before merging."""
    recorded = Session.load(sessions_dir() / f"{scenario_id}.json")
    agent = RefundAgent(model(scenario_id), make_toolbox(sandbox, SCENARIOS[scenario_id].customer_email))
    replayed = run_session(scenario_id, agent, ScriptedCustomer(recorded.customer_messages()), sandbox)
    assert diff_sessions(recorded, replayed) == []
