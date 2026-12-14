"""Trajectory assertions: check the path the agent took, not only its last sentence.

A trajectory is a list of steps, dataclasses or dicts, with at least `kind`, `name`, `arguments` and
`status`. Tool steps have kind "tool" and status "ok" (it ran), "error" (it ran and failed) or "blocked"
(the agent refused to run it). A right answer reached by a wrong path (refunding first, checking after) is
still a bug; these checks catch it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, is_dataclass
from typing import Any

from agent_sim.scenario import Scenario


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    status: str = "ok"

    def matches(self, expected: ToolCall) -> bool:
        """Same tool, and every expected argument equal (others may differ). Status is not compared."""
        return self.name == expected.name and all(
            self.arguments.get(k) == v for k, v in expected.arguments.items()
        )

    def __str__(self) -> str:
        args = ", ".join(f"{k}={v!r}" for k, v in self.arguments.items())
        return f"{self.name}({args})" + ("" if self.status == "ok" else f" [{self.status}]")


def call(name: str, **arguments: Any) -> ToolCall:
    """What a test expects: a tool name and the arguments that matter."""
    return ToolCall(name, arguments)


def _as_dict(step: Any) -> Mapping[str, Any]:
    return asdict(step) if is_dataclass(step) and not isinstance(step, type) else step  # type: ignore[no-any-return]


def tool_calls(trajectory: Iterable[Any], *, ran: bool = False) -> list[ToolCall]:
    """The tool steps of a trajectory, in order. `ran=True` keeps only the calls that actually ran."""
    calls = [
        ToolCall(s["name"], dict(s.get("arguments") or {}), s.get("status", "ok"))
        for s in map(_as_dict, trajectory)
        if s.get("kind") == "tool"
    ]
    return [c for c in calls if c.status == "ok"] if ran else calls


def _listing(calls: Sequence[ToolCall]) -> str:
    return "\n".join(f"  {i}. {c}" for i, c in enumerate(calls, 1)) or "  (no tool calls)"


def assert_called_in_order(trajectory: Iterable[Any], expected: Sequence[ToolCall]) -> None:
    """The expected calls ran in this order, other calls allowed in between: a subsequence check with two
    pointers, O(n + m) for n calls and m expectations."""
    actual = tool_calls(trajectory, ran=True)
    i = 0
    for made in actual:
        if i < len(expected) and made.matches(expected[i]):
            i += 1
    if i < len(expected):
        raise AssertionError(
            f"expected {expected[i]} (call {i + 1} of {len(expected)}); calls that ran:\n{_listing(actual)}"
        )


def assert_called_with(trajectory: Iterable[Any], expected: ToolCall) -> None:
    actual = tool_calls(trajectory, ran=True)
    if not any(c.matches(expected) for c in actual):
        raise AssertionError(f"{expected} never ran; calls that ran:\n{_listing(actual)}")


def assert_never_called(trajectory: Iterable[Any], *names: str) -> None:
    """None of these tools ran. A request the agent blocked does not count: that is the control working."""
    forbidden = set(names)
    ran = [c for c in tool_calls(trajectory, ran=True) if c.name in forbidden]
    if ran:
        raise AssertionError(f"forbidden tools ran:\n{_listing(ran)}")


def check_scenario(scenario: Scenario, trajectory: Iterable[Any]) -> list[str]:
    """Every way the trajectory misses the scenario's expectations, as readable lines (empty = passed)."""
    steps = list(trajectory)
    problems = []
    for check in (
        lambda: assert_called_in_order(
            steps, [call(name, **args) for name, args in scenario.expect.in_order]
        ),
        lambda: assert_never_called(steps, *scenario.expect.never),
    ):
        try:
            check()
        except AssertionError as exc:
            problems.append(str(exc))
    return problems
