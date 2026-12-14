"""Chat with the refund agent in a terminal, against Helios and a local model (see the project README).

    uv run python -m refund_agent erin62@example.org

The email stands for the signed-in customer: it comes from the channel, never from what they type.
Proposals land in REFUND_AGENT_PROPOSALS_DB, where the approval screen picks them up.
"""

from __future__ import annotations

import os
import sys

from llmkit import make_client
from refund_agent.approval import ProposalStore
from refund_agent.loop import RefundAgent
from refund_agent.tools import HeliosGateway, Toolbox


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m refund_agent <customer email>")
    proposals = ProposalStore(os.environ.get("REFUND_AGENT_PROPOSALS_DB", "proposals.db"))
    agent = RefundAgent(make_client(), Toolbox(HeliosGateway.from_env(), proposals, sys.argv[1]))
    print("Type a message; an empty line ends the chat.")
    while text := input("you> ").strip():
        print(f"agent> {agent.reply(text)}")
    for step in agent.trajectory:
        if step.kind in ("tool", "stop"):
            print(f"  [{step.kind}] {step.name} {step.arguments} {step.status}")


if __name__ == "__main__":
    main()
