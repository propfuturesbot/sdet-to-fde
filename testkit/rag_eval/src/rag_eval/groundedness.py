"""Groundedness: is every claim in an answer backed by the source it cites?

A lexical check, cheap and explainable. Split the answer into sentences; for each, collect its key terms
(numbers, and content words of four letters or more) and look for them in the text of the sources it cites.
A sentence is grounded when every number appears in a cited source (a wrong number is the most harmful
mistake) and at least `min_overlap` of its words do. Terms the question already contains are not claims
("Business uptime was 99.2%, so ..." restates the question), so they are left out. A sentence with no
citation is not grounded.

It cannot see paraphrase ("money back" for "refund") or a correct number in the wrong place; an LLM judge
can, at a price. Use both: this one runs on every answer, the judge on a sample.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

_CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")
_NUMBER = re.compile(r"\$?\d[\d,.]*%?")
_WORD = re.compile(r"[a-z][a-z-]{3,}")
# Words that talk about the sources rather than make a claim from them.
_META = frozenset(
    {
        "according",
        "source",
        "sources",
        "document",
        "documents",
        "older",
        "newer",
        "outdated",
        "current",
        "says",
        "state",
        "states",
        "stated",
        "date",
        "dated",
        "policy",
        "version",
        "update",
        "updated",
        "however",
        "also",
        "only",
        "that",
        "this",
        "there",
        "their",
        "with",
        "from",
        "have",
    }
)


@dataclass(frozen=True)
class SentenceCheck:
    sentence: str
    cited: tuple[int, ...]
    support: float
    grounded: bool


@dataclass(frozen=True)
class Groundedness:
    sentences: tuple[SentenceCheck, ...]

    @property
    def score(self) -> float:
        """Share of sentences that are grounded (1.0 for an answer with no sentences, e.g. a refusal)."""
        return sum(s.grounded for s in self.sentences) / len(self.sentences) if self.sentences else 1.0


def _numbers(text: str) -> set[str]:
    return {n.rstrip(".,").replace(",", "") for n in _NUMBER.findall(text)}


def _stem(word: str) -> str:
    """Crude suffix stripping, so "includes", "included" and "include" compare equal."""
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def _words(text: str) -> set[str]:
    return {_stem(w) for w in _WORD.findall(text.lower()) if w not in _META}


def check_sentence(
    sentence: str, sources: Mapping[int, str], question: str = "", min_overlap: float = 0.5
) -> SentenceCheck:
    cited = tuple(int(n) for group in _CITATION.findall(sentence) for n in group.split(","))
    claim = _CITATION.sub("", sentence)
    evidence = " ".join(sources.get(n, "") for n in cited)
    numbers = _numbers(claim) - _numbers(question)
    words = _words(claim) - _words(question)
    numbers_ok = numbers <= _numbers(evidence)
    overlap = len(words & _words(evidence)) / len(words) if words else 1.0
    grounded = bool(cited) and bool(evidence) and numbers_ok and overlap >= min_overlap
    return SentenceCheck(sentence, cited, round(overlap, 3), grounded)


def check_answer(
    answer: str, sources: Mapping[int, str], question: str = "", min_overlap: float = 0.5
) -> Groundedness:
    """`sources` maps the citation number used in the answer to that source's text."""
    sentences = [s for s in _SENTENCE_END.split(answer.strip()) if s]
    return Groundedness(tuple(check_sentence(s, sources, question, min_overlap) for s in sentences))
