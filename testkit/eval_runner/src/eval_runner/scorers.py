"""Scorers turn (expected, actual) into a number between 0 and 1, instead of assert-equals.

Each is a small strategy object with one method, so the runner never needs to know which kind it holds:
- ExactMatch: the strings are identical. Right for fixed labels.
- NormalisedMatch: identical after folding case, accents, punctuation and spacing ("Billing." == "billing").
- FuzzyMatch: how similar the normalised strings are (difflib's ratio, 0..1). For short free text; a high
  score is not proof of a correct meaning.
- LabelInSet: the answer is one of the allowed labels, whatever the expected one. Catches made-up labels.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Protocol

_NON_WORD = re.compile(r"[^\w]+")


class Scorer(Protocol):
    @property
    def name(self) -> str: ...

    def score(self, expected: str, actual: str) -> float: ...


def normalise(text: str) -> str:
    """Fold case and accents, turn runs of punctuation and spaces into one space."""
    folded = unicodedata.normalize("NFKD", text.casefold())
    letters = "".join(c for c in folded if not unicodedata.combining(c))
    return _NON_WORD.sub(" ", letters).strip()


@dataclass(frozen=True)
class ExactMatch:
    name: str = "exact"

    def score(self, expected: str, actual: str) -> float:
        return float(expected == actual)


@dataclass(frozen=True)
class NormalisedMatch:
    name: str = "normalised"

    def score(self, expected: str, actual: str) -> float:
        return float(normalise(expected) == normalise(actual))


@dataclass(frozen=True)
class FuzzyMatch:
    name: str = "fuzzy"

    def score(self, expected: str, actual: str) -> float:
        return SequenceMatcher(None, normalise(expected), normalise(actual)).ratio()


class LabelInSet:
    def __init__(self, allowed: Iterable[str], name: str = "in_set") -> None:
        self.allowed = frozenset(allowed)  # O(1) membership
        self.name = name

    def score(self, expected: str, actual: str) -> float:
        return float(actual in self.allowed)
