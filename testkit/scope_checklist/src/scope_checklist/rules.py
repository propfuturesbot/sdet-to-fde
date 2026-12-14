"""The checklist rules. Each rule is a small class with the same interface, `check(requirements) -> findings`.

That shared interface is the strategy pattern: the runner holds a list of rules and calls each one the same
way, so adding a rule means writing one class and appending it to DEFAULT_RULES; nothing else changes. Rules
that judge one requirement at a time inherit from RequirementRule and only say what is wrong with a single
requirement. Rules that compare requirements (the conflict checks) implement `check` themselves.
"""

from __future__ import annotations

import math
import re
from abc import ABC, abstractmethod
from collections import defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Protocol

from scope_checklist.model import Finding, Requirement

PLACEHOLDERS = {"", "tbd", "tbc", "todo", "?", "-", "—", "n/a", "none", "unknown"}
NOBODY = {"everyone", "everybody", "the team", "team", "we", "us", "all", "someone", "whoever"}

# fmt: off
VAGUE_WORDS = frozenset({
    "fast", "faster", "fastest", "quick", "quickly", "quicker", "better", "best", "seamless", "seamlessly",
    "user-friendly", "smart", "smarter", "intuitive", "robust", "scalable", "asap", "easy", "easier",
    "efficient", "modern", "world-class", "best-in-class", "optimal", "improved", "enhanced",
})
OBSERVABLE_CHECKS = frozenset({
    "assert", "audit", "check", "compare", "compute", "count", "dashboard", "export", "grep", "log", "logs",
    "measure", "median", "query", "replay", "report", "run", "sample", "sum", "test", "tests",
})
# fmt: on

# One token is a run of letters, optionally joined by hyphens ("user-friendly" stays one token).
WORD = re.compile(r"[a-z]+(?:-[a-z]+)*")
NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
UNIT = re.compile(
    r"%|\$|€|£|\b(?:hours?|h|minutes?|min|seconds?|s|ms|days?|weeks?|tickets?|requests?|replies|"
    r"calls|errors?|usd|eur|points?|per)\b"
)
REQ_REF = re.compile(r"\bR\d+\b", re.IGNORECASE)


def words(text: str) -> list[str]:
    """Split text into lowercase word tokens. One linear pass of the regex, O(len(text))."""
    return WORD.findall(text.lower())


def is_blank(value: str) -> bool:
    return value.strip().lower() in PLACEHOLDERS


class Rule(Protocol):
    code: str

    def check(self, requirements: Sequence[Requirement]) -> Iterator[Finding]: ...


class RequirementRule(ABC):
    """A rule that looks at one requirement at a time."""

    code: str

    def check(self, requirements: Sequence[Requirement]) -> Iterator[Finding]:
        for req in requirements:
            if problem := self.problem(req):
                yield Finding(self.code, (req.id,), problem)

    @abstractmethod
    def problem(self, req: Requirement) -> str | None:
        """Why this requirement fails the rule, or None if it passes."""


class Owned(RequirementRule):
    """With no named person, nobody answers questions about the requirement or signs it off."""

    code = "no-owner"

    def problem(self, req: Requirement) -> str | None:
        owner = req.get("owner")
        if is_blank(owner) or owner.lower() in NOBODY:
            return f"no named owner (Owner: {owner or 'missing'})"
        return None


class Measurable(RequirementRule):
    """A target without a number and a unit cannot be met or missed, only argued about."""

    code = "unmeasurable-requirement"

    def problem(self, req: Requirement) -> str | None:
        metric, target = req.get("metric"), req.get("target")
        if is_blank(metric):
            return "no Metric"
        if is_blank(target):
            return "no Target"
        if not NUMBER.search(target):
            return f"Target has no number: {target!r}"
        if not UNIT.search(f"{metric} {target}".lower()):
            return f"no unit in Metric or Target: {metric!r} / {target!r}"
        return None


class Testable(RequirementRule):
    """'How we test' must name something a person or a test can observe, not an opinion to collect later."""

    code = "untestable-requirement"

    def problem(self, req: Requirement) -> str | None:
        how = req.get("how_we_test")
        if is_blank(how):
            return "no 'How we test'"
        if OBSERVABLE_CHECKS.isdisjoint(words(how)):
            return f"'How we test' names no observable check: {how!r}"
        return None


class NoVagueWords(RequirementRule):
    """Words like "fast" or "seamless" read as agreement and mean something different to everyone in the room.

    The scan tokenizes the text once and looks each token up in a frozenset, so it is O(tokens), not
    O(tokens x vague words) as a loop of `if word in text` checks would be.
    """

    code = "vague-word"

    def problem(self, req: Requirement) -> str | None:
        text = " ".join([req.title, req.get("metric"), req.get("target"), req.get("how_we_test")])
        found = sorted({w for w in words(text) if w in VAGUE_WORDS})
        return f"vague words: {', '.join(found)}" if found else None


def _declared(req: Requirement) -> set[str]:
    return {ref.upper() for ref in REQ_REF.findall(req.get("conflicts_with"))}


class DeclaredConflicts:
    """A conflict the scope admits (`Conflicts with: R3`) is fine once someone wrote down the decision."""

    code = "unresolved-conflict"

    def check(self, requirements: Sequence[Requirement]) -> Iterator[Finding]:
        by_id = {req.id: req for req in requirements}  # O(1) lookups by id
        seen: set[frozenset[str]] = set()
        for req in requirements:
            for other_id in sorted(_declared(req)):
                pair = frozenset({req.id, other_id})
                if pair in seen:
                    continue
                seen.add(pair)
                other = by_id.get(other_id)
                if other is None:
                    yield Finding(
                        self.code, (req.id,), f"conflicts with {other_id}, which is not in the scope"
                    )
                elif is_blank(req.get("resolution")) and is_blank(other.get("resolution")):
                    yield Finding(self.code, (req.id, other_id), "declared conflict has no Resolution")


@dataclass(frozen=True)
class Target:
    """A target read as a range [low, high], or as a direction of change ("down 30%").

    Strict and non-strict bounds are treated alike: "< 4" and ">= 4" count as compatible. The checklist would
    rather miss a knife-edge case than raise a false alarm.
    """

    low: float = -math.inf
    high: float = math.inf
    direction: int = 0  # +1 "up", -1 "down", 0 an absolute target

    def conflicts_with(self, other: Target) -> bool:
        if self.direction and other.direction:
            return self.direction != other.direction
        if self.direction or other.direction:
            return False  # a change against an absolute value: cannot tell without the baseline
        return max(self.low, other.low) > min(self.high, other.high)


AT_LEAST = re.compile(
    r">=|≥|>|\bat least\b|\bno less than\b|\bminimum\b|(?<!no )\bmore than\b|\bover\b|\babove\b"
)
AT_MOST = re.compile(
    r"<=|≤|<|\bat most\b|\bno more than\b|\bmaximum\b|\bunder\b|\bbelow\b|(?<!no )\bless than\b"
)
UP = re.compile(r"\b(?:up|increase|raise|grow|more)\b")
DOWN = re.compile(r"\b(?:down|reduce|cut|decrease|lower|fewer)\b")


def parse_target(text: str) -> Target | None:
    """Read the first number in a target and the comparison in front of it. None if there is no number."""
    text = text.lower()
    match = NUMBER.search(text)
    if not match:
        return None
    value = float(match.group().replace(",", ""))
    before = text[: match.start()]
    if AT_LEAST.search(before):
        return Target(low=value)
    if AT_MOST.search(before):
        return Target(high=value)
    if UP.search(before):
        return Target(direction=1)
    if DOWN.search(before):
        return Target(direction=-1)
    return Target(low=value, high=value)


def metric_key(metric: str) -> str:
    """Normalise a metric name so the same quantity matches however it is written.

    Drops anything in parentheses and the unit after a comma, then keeps only the words:
    "Median first-response time (English), hours" -> "median first response time".
    """
    name = re.sub(r"\([^)]*\)", " ", metric.lower()).split(",")[0]
    return " ".join(re.findall(r"[a-z0-9]+", name))


class HiddenConflicts:
    """Two requirements that pull the same metric in opposite directions, and the scope does not say so.

    Grouping by metric name in a dict is one O(n) pass; only requirements that share a metric are compared,
    so the usual case costs O(n) instead of comparing every pair, O(n²).
    """

    code = "hidden-conflict"

    def check(self, requirements: Sequence[Requirement]) -> Iterator[Finding]:
        by_metric: dict[str, list[Requirement]] = defaultdict(list)
        for req in requirements:
            if key := metric_key(req.get("metric")):
                by_metric[key].append(req)

        for key, group in by_metric.items():
            for i, a in enumerate(group):
                for b in group[i + 1 :]:
                    if b.id in _declared(a) or a.id in _declared(b):
                        continue  # declared: DeclaredConflicts judges it
                    ta, tb = parse_target(a.get("target")), parse_target(b.get("target"))
                    if ta and tb and ta.conflicts_with(tb):
                        yield Finding(
                            self.code,
                            (a.id, b.id),
                            f"'{key}': targets {a.get('target')!r} and {b.get('target')!r} cannot both hold",
                        )


DEFAULT_RULES: tuple[Rule, ...] = (
    Testable(),
    Measurable(),
    Owned(),
    NoVagueWords(),
    DeclaredConflicts(),
    HiddenConflicts(),
)
