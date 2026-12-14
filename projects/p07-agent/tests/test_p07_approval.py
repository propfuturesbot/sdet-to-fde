"""Human approval: proposals wait, a person decides, approve pays exactly once, whatever happens on the way.

Money is checked where it lives: in Helios's own refund records for the order (`helios_refunds`)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest
import refund_agent
from refund_agent.approval import ProposalStateError
from refund_agent.tools import OrdersGateway, approval_desk
from streamlit.testing.v1 import AppTest

ERIN, ERIN_ORDER = "erin62@example.org", "ord_100303"
APP = Path(refund_agent.__file__).parent / "approval_app.py"  # of the tree under test
TWO_SEATS = {"order_id": ERIN_ORDER, "amount_cents": 3000, "reason": "Two seats unused"}


@pytest.fixture
def proposal_id(gateway, make_toolbox) -> str:
    """A pending proposal for part of an order, so a second refund would still fit in the balance."""
    return str(make_toolbox(gateway, ERIN).call("propose_refund", TWO_SEATS)["proposal_id"])


class LosesFirstAnswer:
    """Helios makes the refund, but its answer never reaches us (a timeout, a dropped connection)."""

    def __init__(self, inner: OrdersGateway) -> None:
        self.inner, self.lost = inner, False

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)

    def create_refund(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        result = self.inner.create_refund(*args, **kwargs)
        if not self.lost:
            self.lost = True
            raise httpx.ReadTimeout("the answer was lost on the way back")
        return result


def test_p07_approve_issues_one_refund(proposals, gateway, proposal_id, helios_refunds) -> None:
    refund = approval_desk(proposals, gateway).approve(proposal_id, "dana")
    assert [r["amount_cents"] for r in helios_refunds(ERIN_ORDER)] == [3000]
    issued = proposals.get(proposal_id)
    assert (issued.status, issued.decided_by, issued.refund_id) == ("issued", "dana", refund["refund_id"])


@pytest.mark.catches("refund-issued-twice")
def test_p07_approving_twice_refunds_once(proposals, gateway, proposal_id, helios_refunds) -> None:
    """A double click, or two people with the same screen open."""
    desk = approval_desk(proposals, gateway)
    first = desk.approve(proposal_id, "dana")
    second = desk.approve(proposal_id, "sam")
    assert first["refund_id"] == second["refund_id"]
    assert len(helios_refunds(ERIN_ORDER)) == 1


@pytest.mark.catches("refund-issued-twice")
def test_p07_retrying_after_a_lost_answer_refunds_once(
    proposals, gateway, proposal_id, helios_refunds
) -> None:
    """The refund was made but we never heard back, so the proposal still looks unpaid and the person
    clicks again. The same Idempotency-Key makes Helios answer with the refund it already made."""
    desk = approval_desk(proposals, LosesFirstAnswer(gateway))
    with pytest.raises(httpx.ReadTimeout):
        desk.approve(proposal_id, "dana")
    assert proposals.get(proposal_id).status == "approved"  # approved, not confirmed: shown as "Retry refund"
    desk.approve(proposal_id, "dana")
    assert len(helios_refunds(ERIN_ORDER)) == 1
    assert proposals.get(proposal_id).status == "issued"


def test_p07_reject_moves_no_money_and_cannot_be_approved_later(
    proposals, gateway, proposal_id, helios_refunds
) -> None:
    desk = approval_desk(proposals, gateway)
    assert desk.reject(proposal_id, "dana").status == "rejected"
    with pytest.raises(ProposalStateError, match="already rejected"):
        desk.approve(proposal_id, "sam")
    assert helios_refunds(ERIN_ORDER) == []


def test_p07_the_approval_screen_approves_once(proposals, gateway, proposal_id, helios_refunds) -> None:
    app = AppTest.from_file(str(APP), default_timeout=10)
    app.session_state["desk"] = approval_desk(proposals, gateway)
    app.run()
    assert app.button(key=f"approve-{proposal_id}").disabled  # no name, no decision
    app.text_input(key="reviewer").input("dana").run()
    assert "USD 30.00" in app.markdown[0].value
    app.button(key=f"approve-{proposal_id}").click().run()
    assert not app.exception
    assert app.success[0].value.startswith("Refunded USD 30.00")
    assert len(helios_refunds(ERIN_ORDER)) == 1
    assert proposals.get(proposal_id).decided_by == "dana"
