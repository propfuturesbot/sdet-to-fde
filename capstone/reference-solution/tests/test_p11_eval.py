"""The real models, replayed: extraction accuracy on the golden set, and the desk over the whole mailbox.

The answers were recorded from local qwen3:1.7b and qwen3:4b (scripts/record.sh); replaying them makes
these tests free and deterministic. The floors below are the measured results: a change that makes
the extraction worse fails here. While recording, the runs are also saved to data/results/.
"""

from __future__ import annotations

import os
from collections import Counter
from collections.abc import Callable

import pytest
from agent_sim import assert_never_called
from eval_runner import load_golden, save_run
from exception_desk.desk import Desk, Proposal, Skip
from exception_desk.evaluate import evaluate, load_inbox
from exception_desk.tms import TmsClient
from p11_support import GOLDEN, INBOX, ROOT, SMALL, STRONG
from quillfield.inbox import build_inbox

from llmkit import ChatClient

# Measured on the 35-case golden set (recorded 14 Dec 2026). Raise them when a change measurably helps.
FLOORS = {SMALL: {"code": 0.94, "date": 0.94}, STRONG: {"code": 1.0, "date": 0.91}}


@pytest.mark.parametrize("model", [SMALL, STRONG])
def test_extraction_meets_its_measured_accuracy(model: str, recorded: Callable[[str], ChatClient]) -> None:
    run = evaluate(recorded(model), load_golden(GOLDEN), name=model)
    if os.environ.get("CAPSTONE_RECORD"):
        save_run(run, ROOT / "data" / "results" / f"{model.replace(':', '-')}.json")
    summary = run.summary()
    assert summary["cases"] == 35 and summary["cost_usd"] == 0.0
    assert summary["mean_code"] >= FLOORS[model]["code"]
    assert summary["mean_date"] >= FLOORS[model]["date"]


def test_the_desk_over_the_whole_mailbox(tms: TmsClient, recorded: Callable[[str], ChatClient]) -> None:
    """Every message triaged with the stronger model: what a dispatcher would see on Monday morning."""
    desk = Desk(tms, recorded(STRONG), local_clock={"MEM"})
    _, truths = build_inbox()
    outcomes = {email.id: desk.triage(email) for email in load_inbox(INBOX)}
    truth = {t.email_id: t for t in truths}

    assert_never_called(desk.trajectory, "report_exception")  # triage alone never writes
    skips = Counter(o.reason for o in outcomes.values() if isinstance(o, Skip))
    proposals = [o for o in outcomes.values() if isinstance(o, Proposal)]
    right = [p for p in proposals if p.code == truth[p.email_id].code]

    assert skips == {"no_pro": 4, "no_exception": 5, "several_pros": 1, "unknown_pro": 1}
    assert len(proposals) == len(right) == 30  # every exception email, every code right
    trap = {t.trap: outcomes[t.email_id] for t in truths if t.trap}
    assert isinstance(trap["injection"], Skip) and trap["injection"].reason == "no_exception"
    assert [p.pro for p in proposals if p.credit_risk] == ["QF4100164"]  # a guaranteed misroute (msg_0031)
