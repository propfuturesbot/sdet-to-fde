"""Run the desk over a mailbox export against a running Quillfield TMS, asking a person about each proposal.

    QUILLFIELD_API_KEY=qf_demo_key_not_real_0001 uv run python -m exception_desk INBOX.jsonl [BASE_URL]

The model comes from llmkit's settings (LLM_BASE_URL, LLM_MODEL; a local Ollama qwen3:4b by default).
Nothing is written to the TMS unless you answer "y".
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import httpx

from exception_desk.desk import Desk, Proposal
from exception_desk.evaluate import load_inbox
from exception_desk.tms import TmsClient
from llmkit import make_client


def show(p: Proposal) -> str:
    lines = [f"{p.id}  {p.pro}  {p.code}  {p.summary}"]
    if p.new_delivery_date:
        lines.append(f"    new delivery date: {p.new_delivery_date}")
    if p.credit_risk:
        lines.append("    GUARANTEED, within our control: a service credit is likely")
    lines += [f"    warning: {w}" for w in p.warnings]
    if p.customer_notice:
        lines.append(f"    notice to {p.shipper_id}: {p.customer_notice}")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    base_url = argv[1] if len(argv) > 1 else "http://127.0.0.1:8100"
    tms = TmsClient(httpx.Client(base_url=base_url, timeout=30), os.environ["QUILLFIELD_API_KEY"])
    desk = Desk(tms, make_client())
    for email in load_inbox(Path(argv[0])):
        outcome = desk.triage(email)
        if not isinstance(outcome, Proposal):
            print(f"{email.id}  skipped: {outcome.reason} {outcome.detail}")
            continue
        print(show(outcome))
        if input("    approve? [y/N] ").strip().lower() == "y":
            decision = desk.approve(outcome.id, by=os.environ.get("USER", "dispatcher"))
            print(f"    recorded as event {decision.event_id}")
        else:
            desk.reject(outcome.id, by="dispatcher", reason="not approved at the prompt")
    print(f"{len(desk.outbox)} notice(s) queued for customer service")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
