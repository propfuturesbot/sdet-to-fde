"""Customers for an agent to talk to: a model playing one (tau-bench style), or a fixed list of messages.

The simulated customer gets a goal and facts only it knows. It reveals a fact when asked, so the test sees
whether the agent asks for what it needs instead of guessing. Roles are flipped in its conversation: its own
lines are "assistant", the agent's are "user". It ends the chat by writing STOP. The idea and the STOP
convention are adapted from tau-bench (Sierra Research, MIT); the code is written from scratch.
"""

from __future__ import annotations

from collections.abc import Sequence

from agent_sim.scenario import Scenario
from llmkit import ChatClient, Message

STOP = "###STOP###"

PROMPT = """You are role-playing a customer who is chatting with a company's support assistant.

Your goal: {goal}
Facts you know:
{facts}

Write only your next message to the assistant: one to three short, plain sentences. Share a fact when the
assistant asks for it; never invent facts that are not listed. Do not play the assistant.
When your goal is met, or the assistant has clearly refused or passed you to a colleague, reply with
exactly {stop}"""


class SimulatedCustomer:
    def __init__(self, client: ChatClient, scenario: Scenario) -> None:
        self.client = client
        self.scenario = scenario
        facts = "\n".join(f"- {fact}" for fact in scenario.facts) or "- (none)"
        self.history: list[Message] = [
            {"role": "system", "content": PROMPT.format(goal=scenario.goal, facts=facts, stop=STOP)},
            {"role": "assistant", "content": scenario.opening},
        ]

    def opening(self) -> str:
        return self.scenario.opening

    def respond(self, agent_reply: str) -> str | None:
        """The customer's next message, or None when they are done."""
        self.history.append({"role": "user", "content": agent_reply})
        text = self.client.chat(self.history).text.strip()
        self.history.append({"role": "assistant", "content": text})
        return None if not text or STOP in text else text


class ScriptedCustomer:
    """Says the given messages in order, whatever the agent answers. Replays a recorded conversation."""

    def __init__(self, messages: Sequence[str]) -> None:
        self.messages = list(messages)
        self._next = 1

    def opening(self) -> str:
        return self.messages[0]

    def respond(self, agent_reply: str) -> str | None:
        if self._next >= len(self.messages):
            return None
        self._next += 1
        return self.messages[self._next - 1]
