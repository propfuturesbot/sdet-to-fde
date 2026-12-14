"""Mask personal data before any text leaves for a model, and put it back in the answer afterwards.

Each value becomes a typed placeholder (`[EMAIL_1]`, `[PHONE_1]`, ...). The same value always gets the same
placeholder within one ticket, so the model can still tell "the same order twice" from "two orders". The
mapping from placeholder to value never leaves this process: the model only ever sees placeholders.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field

# Order matters: the first pattern to claim a span wins, so the strictest shapes go first.
PATTERNS: dict[str, re.Pattern[str]] = {
    # local@domain.tld: letters, digits and . _ % + - before the @; at least one dot in the domain.
    "EMAIL": re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+"),
    # Four groups of four digits (spaces or dashes allowed), the shape of a payment card. Checked before
    # phones, because a phone pattern would happily eat the first ten digits of a card number.
    "CARD": re.compile(r"(?<!\d)\d{4}(?:[ -]?\d{4}){2}[ -]?\d{1,7}(?!\d)"),
    # Helios order ids: ord_ followed by digits.
    "ORDER": re.compile(r"\bord_\d+\b"),
    # North-American numbers as Faker writes them: optional +1 / 001 prefix, (555) or 555, then 555 5555
    # with - . or space between groups (or none), then an optional extension x123.
    "PHONE": re.compile(
        r"(?<![\w+])(?:\+?\d{1,3}[-. ]?)?(?:\(\d{3}\)|\d{3})[-. ]?\d{3}[-. ]?\d{4}(?:\s?x\d{1,6})?(?!\w)"
    ),
}

PLACEHOLDER = re.compile(r"\[(?:EMAIL|CARD|ORDER|PHONE|NAME)_\d+\]")


@dataclass
class Redactor:
    """One per ticket (or per conversation): it remembers which placeholder stands for which value.

    `names` are extra literal strings to mask, such as the requester's or the account's name, which no
    regex can recognise reliably."""

    names: Iterable[str] = ()
    mapping: dict[str, str] = field(default_factory=dict)  # placeholder -> original value
    _by_value: dict[str, str] = field(default_factory=dict)  # original value -> placeholder (O(1) reuse)
    _counts: dict[str, int] = field(default_factory=dict)

    def _placeholder(self, kind: str, value: str) -> str:
        if value not in self._by_value:
            self._counts[kind] = self._counts.get(kind, 0) + 1
            placeholder = f"[{kind}_{self._counts[kind]}]"
            self._by_value[value] = placeholder
            self.mapping[placeholder] = value
        return self._by_value[value]

    def redact(self, text: str) -> str:
        names = sorted({n for n in self.names if n.strip()}, key=len, reverse=True)  # longest wins a tie
        if names:
            text = re.compile("|".join(map(re.escape, names))).sub(self._replacer("NAME"), text)
        for kind, pattern in PATTERNS.items():
            text = pattern.sub(self._replacer(kind), text)
        return text

    def _replacer(self, kind: str) -> Callable[[re.Match[str]], str]:
        return lambda match: self._placeholder(kind, match.group())

    def restore(self, text: str) -> str:
        """Put the original values back. Unknown placeholders (a model inventing [EMAIL_9]) are kept."""
        return PLACEHOLDER.sub(lambda m: self.mapping.get(m.group(), m.group()), text)

    def restore_stream(self, chunks: Iterable[str]) -> Iterator[str]:
        """Restore a streamed answer. A placeholder can be split across chunks ("[ORD", "ER_1]"), so text from
        an unclosed "[" onwards is held back until its "]" arrives (or it grows too long to be one)."""
        pending = ""
        for chunk in chunks:
            pending += chunk
            cut = pending.rfind("[")
            if cut == -1 or "]" in pending[cut:] or len(pending) - cut > 16:
                cut = len(pending)
            if cut:
                yield self.restore(pending[:cut])
                pending = pending[cut:]
        if pending:
            yield self.restore(pending)


def redact(text: str) -> str:
    """Mask without keeping a mapping: for logs and anything else that must never be restored."""
    return Redactor().redact(text)
