"""The release gate on project 5's recorded eval runs (data/runs/): routed is the pinned baseline (96.5%).

The proposed change for release 2 is "tag with qwen3:1.7b alone: no escalations, a third of the cost". On
the golden set it scores 93.0%: 3.5 points down, inside the 4 points of noise project 5 measured, so a gate
on the mean alone lets it through. Three tickets that were right are now wrong (t10008, t11777, t90002), and
at temperature 0 those flips are real.
"""

from __future__ import annotations

import pytest
from helios_ops.release import BASELINE, check_release
from helios_ops.sim import RUNS


@pytest.mark.catches("model-change-drops-accuracy")
def test_switching_to_the_small_model_alone_is_blocked() -> None:
    result = check_release(RUNS / "small.json")
    assert not result.passed
    assert result.regressions == ["t10008", "t11777", "t90002"]
    assert result.fixes == ["t10568"]
    assert (round(result.baseline_score, 4), round(result.candidate_score, 4)) == (0.9649, 0.9298)


def test_the_strong_model_alone_passes() -> None:
    result = check_release(RUNS / "strong.json")
    assert result.passed, result.summary()
    assert result.regressions == [] and result.fixes == ["t90003"]


def test_the_baseline_passes_against_itself() -> None:
    assert check_release(BASELINE).passed
