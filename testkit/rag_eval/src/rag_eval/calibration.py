"""Calibrating a judge: how often does it agree with people who labelled the same answers?

- Exact agreement: share of answers where judge and human gave the same score.
- Within one: share where they differ by at most one point (on a 1-5 scale, 4 vs 5 is a soft disagreement).
- Cohen's kappa: agreement corrected for chance. kappa = (p_o - p_e) / (1 - p_e), where p_o is the observed
  exact agreement and p_e the agreement two raters would reach by chance with their own score frequencies
  (sum over scores of p_human(score) * p_judge(score)). 0 means no better than chance, 1 perfect; above 0.6
  is usually read as substantial. A judge that always says 5 on a set of mostly good answers gets high
  exact agreement and a kappa near 0, which is why kappa is reported alongside it.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Agreement:
    n: int
    exact: float
    within_one: float
    kappa: float


def cohens_kappa(a: Sequence[int], b: Sequence[int]) -> float:
    if len(a) != len(b) or not a:
        raise ValueError("need two equally long, non-empty lists of scores")
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    count_a, count_b = Counter(a), Counter(b)
    expected = sum(count_a[s] * count_b[s] for s in count_a.keys() | count_b.keys()) / (n * n)
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def agreement(human: Sequence[int], judge: Sequence[int]) -> Agreement:
    pairs = list(zip(human, judge, strict=True))
    n = len(pairs)
    return Agreement(
        n=n,
        exact=sum(h == j for h, j in pairs) / n,
        within_one=sum(abs(h - j) <= 1 for h, j in pairs) / n,
        kappa=cohens_kappa(human, judge),
    )
