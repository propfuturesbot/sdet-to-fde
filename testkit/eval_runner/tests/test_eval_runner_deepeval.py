"""Then the tool: the same label check as a DeepEval test (DeepEval, Apache-2.0; skipped when not installed).

    uv pip install deepeval && uv run pytest testkit/eval_runner/tests/test_eval_runner_deepeval.py

DeepEval's built-in metrics mostly ask another LLM to judge (G-Eval and friends, an OpenAI key by default). A
fixed label needs no judge, so this is a custom metric: exact match, the same rule as our ExactMatch scorer.
What DeepEval adds: its test-case format, a report, and judge metrics for free text such as summaries.
"""

from __future__ import annotations

import pytest

deepeval = pytest.importorskip("deepeval")
from deepeval import assert_test  # noqa: E402
from deepeval.metrics import BaseMetric  # noqa: E402
from deepeval.test_case import LLMTestCase  # noqa: E402

# (ticket text, the model's label, the golden label): in a real run these come from a results file.
CASES = [
    ("Subject: Charged twice | Our card was charged twice for the Team plan.", "billing", "billing"),
    ("Subject: Doppelte Abbuchung | Uns wurde der Tarif doppelt abgebucht.", "billing", "billing"),
    ("Subject: ¿Dónde está mi reembolso? | El reembolso todavía no llegó.", "refund", "refund"),
]


class LabelMatch(BaseMetric):
    def __init__(self) -> None:
        self.threshold = 1.0

    def measure(self, test_case: LLMTestCase, *args: object, **kwargs: object) -> float:
        self.score = float(test_case.actual_output == test_case.expected_output)
        self.success = self.score >= self.threshold
        return self.score

    async def a_measure(self, test_case: LLMTestCase, *args: object, **kwargs: object) -> float:
        return self.measure(test_case)

    def is_successful(self) -> bool:
        return bool(self.success)

    @property
    def __name__(self) -> str:  # type: ignore[override]
        return "Label match"


@pytest.mark.parametrize(("text", "actual", "expected"), CASES)
def test_label_with_deepeval(text: str, actual: str, expected: str) -> None:
    assert_test(LLMTestCase(input=text, actual_output=actual, expected_output=expected), [LabelMatch()])
