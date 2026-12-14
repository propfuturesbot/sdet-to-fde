from __future__ import annotations

import pytest
from rag_eval import agreement, cohens_kappa


def test_rag_eval_kappa_of_identical_raters_is_one() -> None:
    assert cohens_kappa([1, 2, 3, 5], [1, 2, 3, 5]) == 1.0


def test_rag_eval_kappa_matches_a_worked_example() -> None:
    # 50 items, yes/no: 20 yes-yes, 15 no-no, 5 yes-no, 10 no-yes. p_o = 0.7, p_e = 0.5*0.6 + 0.5*0.4 = 0.5.
    a = [1] * 20 + [0] * 15 + [1] * 5 + [0] * 10
    b = [1] * 20 + [0] * 15 + [0] * 5 + [1] * 10
    assert cohens_kappa(a, b) == pytest.approx(0.4)


def test_rag_eval_a_judge_that_always_says_5_agrees_often_but_has_no_kappa() -> None:
    human = [5, 5, 5, 5, 5, 5, 5, 5, 4, 1]
    result = agreement(human, [5] * 10)
    assert (result.exact, result.within_one, result.kappa) == (0.8, 0.9, 0.0)


def test_rag_eval_kappa_needs_paired_scores() -> None:
    with pytest.raises(ValueError):
        cohens_kappa([1, 2], [1])
