"""The approval screen: refund proposals wait here until a person approves or rejects them.

Run from projects/p07-agent (so .streamlit/config.toml applies):
    uv run streamlit run solution/src/refund_agent/approval_app.py
Approve issues the refund with an Idempotency-Key derived from the proposal, so a double click, a second tab
or a retry after a timeout can never pay twice.
"""

from __future__ import annotations

import os

import httpx
import streamlit as st

from refund_agent.approval import ApprovalDesk, Proposal, ProposalStateError, ProposalStore
from refund_agent.tools import HeliosGateway, ToolError, approval_desk


def desk_from_env() -> ApprovalDesk:
    store = ProposalStore(os.environ.get("REFUND_AGENT_PROPOSALS_DB", "proposals.db"))
    return approval_desk(store, HeliosGateway.from_env())


def current_desk() -> ApprovalDesk:
    """One desk per browser session. Tests put their own in session_state before the first run."""
    if "desk" not in st.session_state:
        st.session_state.desk = desk_from_env()
    desk: ApprovalDesk = st.session_state.desk
    return desk


def money(cents: int, currency: str) -> str:
    return f"{currency} {cents / 100:,.2f}"


def act(desk: ApprovalDesk, proposal: Proposal, decision: str, reviewer: str) -> None:
    try:
        if decision == "approve":
            refund = desk.approve(proposal.id, reviewer)
            st.session_state.notice = (
                f"Refunded {money(proposal.amount_cents, proposal.currency)} ({refund['refund_id']})."
            )
        else:
            desk.reject(proposal.id, reviewer)
            st.session_state.notice = f"Rejected {proposal.id}. No money moved."
    except (ToolError, ProposalStateError, httpx.HTTPError) as exc:
        st.session_state.problem = (
            f"{proposal.id}: the refund could not be confirmed ({exc}). "
            "Approving again is safe: it cannot pay twice."
        )


def card(desk: ApprovalDesk, proposal: Proposal, reviewer: str) -> None:
    with st.container(border=True):
        text, approve, reject = st.columns([4, 1, 1], vertical_alignment="center")
        text.markdown(
            f"**{money(proposal.amount_cents, proposal.currency)}** on `{proposal.order_id}`  \n"
            f"{proposal.customer_email}  \n{proposal.reason}"
        )
        label = "Approve" if proposal.status == "pending" else "Retry refund"
        if approve.button(label, key=f"approve-{proposal.id}", type="primary", disabled=not reviewer):
            act(desk, proposal, "approve", reviewer)
            st.rerun()
        if proposal.status == "pending" and reject.button(
            "Reject", key=f"reject-{proposal.id}", disabled=not reviewer
        ):
            act(desk, proposal, "reject", reviewer)
            st.rerun()


def main() -> None:
    st.set_page_config(page_title="Refund approvals", layout="centered")
    desk = current_desk()
    st.title("Refund approvals")
    reviewer = st.text_input("Your name", key="reviewer", help="Every decision is recorded with it.")
    if notice := st.session_state.pop("notice", None):
        st.success(notice)
    if problem := st.session_state.pop("problem", None):
        st.error(problem)

    stuck = desk.proposals.list("approved")  # approved, but Helios never confirmed the refund
    pending = desk.proposals.list("pending")
    st.caption(f"{len(pending)} waiting for a decision")
    if not reviewer:
        st.info("Enter your name to approve or reject.")
    for proposal in [*stuck, *pending]:
        card(desk, proposal, reviewer)

    decided = [p for p in desk.proposals.list() if p.status in ("issued", "rejected")]
    if decided:
        st.subheader("Decided")
        rows = [
            {
                "proposal": p.id,
                "order": p.order_id,
                "amount": money(p.amount_cents, p.currency),
                "status": p.status,
                "by": p.decided_by,
                "refund": p.refund_id,
            }
            for p in reversed(decided)
        ]
        st.dataframe(rows, hide_index=True)


main()
