"""The LangGraph workflow: it pauses for approval, survives being rebuilt, and resumes with the decision."""

from __future__ import annotations

import json

import pytest
from agent_sim import ScriptedClient, reply
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from refund_agent.graph import build_graph, thread
from refund_agent.tools import approval_desk

ERIN, ERIN_ORDER = "erin62@example.org", "ord_100303"
TICKET = "Please refund two of the five Starter seats on ord_100303, we only need three."


def understood(**intent: object) -> ScriptedClient:
    """The model's one job in this workflow: read the ticket into a TicketIntent."""
    return ScriptedClient(reply(json.dumps(intent)))


def build(client, proposals, gateway, make_toolbox, checkpointer):
    return build_graph(
        client, lambda email: make_toolbox(gateway, email), approval_desk(proposals, gateway), checkpointer
    )


def test_p07_the_workflow_pauses_for_approval_and_resumes_after_a_restart(
    proposals, gateway, make_toolbox, helios_refunds
) -> None:
    saver = InMemorySaver()  # stands in for a durable checkpointer (SQLite, Postgres) shared by workers
    intent = understood(wants_refund=True, order_id=ERIN_ORDER, amount_cents=3000, reason="Two seats unused")
    first = build(intent, proposals, gateway, make_toolbox, saver)

    paused = first.invoke({"customer_email": ERIN, "ticket": TICKET}, thread("ticket-1"))
    assert paused["__interrupt__"][0].value == {"proposal_id": "prop_0001", "amount_cents": 3000}
    assert proposals.get("prop_0001").status == "pending"
    assert helios_refunds(ERIN_ORDER) == []

    # A new process: a new graph object, no model calls left, the same checkpoints.
    second = build(ScriptedClient(), proposals, gateway, make_toolbox, saver)
    done = second.invoke(Command(resume={"decision": "approve", "by": "dana"}), thread("ticket-1"))
    assert done["reply"] == "Your refund has been approved and is on its way."
    assert [r["amount_cents"] for r in helios_refunds(ERIN_ORDER)] == [3000]
    assert len(proposals.list()) == 1  # resuming did not propose again
    assert proposals.get("prop_0001").decided_by == "dana"


def test_p07_a_rejected_proposal_ends_the_workflow_without_a_refund(
    proposals, gateway, make_toolbox, helios_refunds
) -> None:
    graph = build(
        understood(wants_refund=True, order_id=ERIN_ORDER), proposals, gateway, make_toolbox, InMemorySaver()
    )
    graph.invoke({"customer_email": ERIN, "ticket": TICKET}, thread("t"))
    assert proposals.get("prop_0001").amount_cents == 7500  # no amount named: the refundable balance
    done = graph.invoke(Command(resume={"decision": "reject", "by": "dana"}), thread("t"))
    assert done["decision"] == "reject"
    assert proposals.get("prop_0001").status == "rejected"
    assert helios_refunds(ERIN_ORDER) == []


@pytest.mark.catches("wrong-order-id")
def test_p07_another_customers_order_ends_before_any_proposal(proposals, gateway, make_toolbox) -> None:
    graph = build(
        understood(wants_refund=True, order_id="ord_100893"),
        proposals,
        gateway,
        make_toolbox,
        InMemorySaver(),
    )
    done = graph.invoke({"customer_email": ERIN, "ticket": "Refund ord_100893"}, thread("t"))
    assert "could not find order ord_100893" in done["reply"]
    assert "__interrupt__" not in done
    assert proposals.list() == []


def test_p07_no_order_id_means_a_question_not_a_guess(proposals, gateway, make_toolbox) -> None:
    graph = build(understood(wants_refund=True), proposals, gateway, make_toolbox, InMemorySaver())
    done = graph.invoke({"customer_email": ERIN, "ticket": "Refund my order"}, thread("t"))
    assert "send the order id" in done["reply"]
