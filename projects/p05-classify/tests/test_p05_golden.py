"""Classification on the golden set, replayed from answers recorded against the real local models.

The thresholds sit a little under what was measured when the answers were recorded (see
course/p05/accuracy-report.md), so a prompt or code change that costs accuracy fails here.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from eval_runner import ExactMatch, LabelInSet, RunResult, TaskOutput, load_golden, run_eval
from ticket_ai.classify import LABELS, classify
from ticket_ai.routing import Router
from ticket_ai.tickets import Ticket

from llmkit import ChatClient

SMALL, STRONG = "qwen3:1.7b", "qwen3:4b"
CASSETTE = "golden.jsonl"
Recorded = Callable[[str, str], ChatClient]
# Minimum accuracy (share of exact label matches), a few points under what the recorded answers score
# (small/strong: English 0.89/0.97, other languages 1.0/1.0, routed 0.965 overall; accuracy-report.md).
EN_SMALL, EN_STRONG = 0.85, 0.9
OTHER_SMALL, OTHER_STRONG = 0.9, 0.9
ROUTED = 0.9


def label_of(client: ChatClient) -> Callable[[dict[str, object]], TaskOutput]:
    def task(case_input: dict[str, object]) -> TaskOutput:
        tag, result = classify(client, Ticket.model_validate(case_input))
        return TaskOutput(tag.label, [result])

    return task


def evaluate(golden_path: Path, task: Callable[[dict[str, object]], TaskOutput], name: str) -> RunResult:
    return run_eval(load_golden(golden_path), task, [ExactMatch(), LabelInSet(LABELS)], name=name)


@pytest.fixture(scope="module")
def small_run(golden_path: Path, recorded: Recorded) -> RunResult:
    return evaluate(golden_path, label_of(recorded(CASSETTE, SMALL)), SMALL)


@pytest.fixture(scope="module")
def strong_run(golden_path: Path, recorded: Recorded) -> RunResult:
    return evaluate(golden_path, label_of(recorded(CASSETTE, STRONG)), STRONG)


@pytest.fixture(scope="module")
def routed_run(golden_path: Path, recorded: Recorded) -> RunResult:
    router = Router(recorded(CASSETTE, SMALL), recorded(CASSETTE, STRONG))

    def task(case_input: dict[str, object]) -> TaskOutput:
        routed = router.classify(Ticket.model_validate(case_input))
        return TaskOutput(routed.tag.label, routed.calls)

    return evaluate(golden_path, task, "routed")


def non_english(run: RunResult) -> float:
    scores = [c.scores["exact"] for c in run.cases if "en" not in c.tags]
    return sum(scores) / len(scores)


def test_golden_set_has_fifty_seeded_cases_in_five_languages(golden_path: Path) -> None:
    cases = load_golden(golden_path)
    seeded = [c for c in cases if "hard" not in c.tags]
    assert len(seeded) == 50
    assert {c.tags[0] for c in seeded} == {"en", "es", "de", "fr", "pt"}
    assert {c.expected for c in seeded} == set(LABELS)


def test_small_model_on_english_tickets(small_run: RunResult) -> None:
    assert small_run.by_tag()["en"] >= EN_SMALL


def test_strong_model_on_english_tickets(strong_run: RunResult) -> None:
    assert strong_run.by_tag()["en"] >= EN_STRONG


def test_small_model_on_non_english_tickets(small_run: RunResult) -> None:
    """Not a bug-catcher, and that is a finding: qwen3:1.7b ignores the starter's "label non-English tickets
    'other'" and tags them correctly anyway. The stronger model follows the bad instruction (next test)."""
    assert non_english(small_run) >= OTHER_SMALL


@pytest.mark.catches("non-english-fails")
def test_strong_model_on_non_english_tickets(strong_run: RunResult) -> None:
    assert non_english(strong_run) >= OTHER_STRONG


@pytest.mark.catches("non-english-fails")
def test_routed_accuracy_on_the_whole_golden_set(routed_run: RunResult) -> None:
    assert routed_run.summary()["mean_exact"] >= ROUTED


@pytest.mark.catches("free-text-label")
def test_every_answer_is_one_of_the_eight_labels(small_run: RunResult, strong_run: RunResult) -> None:
    """A label outside the set ("other") is valid JSON and a wrong answer: the schema must refuse it."""
    assert small_run.summary()["mean_in_set"] == strong_run.summary()["mean_in_set"] == 1.0
