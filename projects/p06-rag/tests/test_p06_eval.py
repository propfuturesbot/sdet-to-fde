"""The eval as a release gate: retrieval hit rate, refusals, conflicts, groundedness, judge and calibration.

Thresholds are the measured values of the solution (replayed qwen3:4b and nomic-embed-text), rounded down a
little: a change that makes the assistant worse than what was shipped fails here. Retrieval and the
end-to-end refusal/conflict checks run the code of the tree under test; groundedness and the judge read the
recorded run of the solution (data/answers-solution.json), the release candidate the go/no-go is about.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from statistics import mean
from typing import Any

import pytest
from helios.help_centre.corpus import HERE
from rag_eval import agreement, check_answer, hit_rate_at_k, judge_answer, load_questions

from llmkit import ReplayClient

DATA = Path(__file__).resolve().parents[1] / "data"
QUESTIONS = load_questions(HERE / "eval_questions.json")
BY_ID = {q.id: q for q in QUESTIONS}
UNANSWERABLE = [q for q in QUESTIONS if q.type == "unanswerable"]


def recorded(tree: str) -> list[dict[str, Any]]:
    return json.loads((DATA / f"answers-{tree}.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def judge() -> ReplayClient:
    return ReplayClient(DATA / "cassettes" / "judge.jsonl", None, "replay", model="qwen3:4b")


def slugs(assistant: Any, k: int) -> Any:
    return lambda question, _k: [h.chunk.doc_slug for h in assistant.kb.search(question, "agent", k).hits]


@pytest.mark.parametrize(("k", "threshold"), [(1, 0.94), (3, 1.0), (5, 1.0)])  # measured 0.944, 1, 1
def test_p06_retrieval_hit_rate(assistant, k: int, threshold: float) -> None:
    result = hit_rate_at_k(QUESTIONS, slugs(assistant, k), k)
    assert result.total == 36
    assert result.rate >= threshold, result.misses


@pytest.mark.catches("unsupported-answer")
def test_p06_unanswerable_questions_are_refused(assistant) -> None:
    refused = [q.id for q in UNANSWERABLE if assistant.ask(q.question).refused]
    assert len(refused) >= 6, refused  # measured 6 of 7; q41 (the EU "city") is the open near miss


@pytest.mark.catches("unsupported-answer")
def test_p06_an_off_topic_question_is_refused(assistant) -> None:
    assert assistant.ask("What is the weather in Paris tomorrow?").refused


@pytest.mark.parametrize("qid", ["q33", "q34", "q35"])
def test_p06_the_newer_refund_policy_wins(assistant, qid: str) -> None:
    answer = assistant.ask(BY_ID[qid].question)
    assert re.search(r"\b30[- ]day", answer.text), answer.text
    assert not answer.text.lower().startswith("no"), answer.text


@pytest.mark.catches("stale-doc-wins")
def test_p06_the_newer_sso_article_wins(assistant) -> None:
    """The 2025 article says SSO is Business only; since May 2026 Team has it too."""
    answer = assistant.ask(BY_ID["q36"].question)
    assert answer.text.startswith("Yes"), answer.text


def test_p06_the_release_candidate_answers_what_it_can() -> None:
    answered = [a for a in recorded("solution") if a["id"] in BY_ID and BY_ID[a["id"]].source_slugs]
    assert len(answered) == 36
    assert sum(not a["refused"] for a in answered) == 36


def test_p06_the_release_candidate_is_grounded() -> None:
    scores = [
        check_answer(a["answer"], {c["n"]: c["text"] for c in a["cited"]}, a["question"]).score
        for a in recorded("solution")
        if not a["refused"]
    ]
    assert len(scores) == 38
    assert mean(scores) >= 0.9  # measured 0.917


@pytest.fixture(scope="module")
def labelled(judge) -> list[dict[str, Any]]:
    """The 30 human-labelled answers (20 solution, 10 starter), each with the judge's score."""
    rows = [json.loads(line) for line in (DATA / "human_labels.jsonl").read_text().splitlines() if line]
    for row in rows:
        row["judge_score"] = judge_answer(judge, row["question"], row["reference"], row["answer"]).score
    return rows


def test_p06_the_judge_agrees_with_the_human_labels(labelled) -> None:
    result = agreement([r["human_score"] for r in labelled], [r["judge_score"] for r in labelled])
    assert result.n == 30
    # Measured 0.567 exact, 0.833 within one, kappa 0.395 (fair to moderate): good enough to watch trends,
    # not to gate a release on its own. See course/p06/go-no-go.md.
    assert result.exact >= 0.55
    assert result.within_one >= 0.8
    assert result.kappa >= 0.35


def test_p06_judge_and_humans_rank_the_solution_above_the_starter(labelled) -> None:
    def mean_of(key: str, tree: str) -> float:
        return mean(r[key] for r in labelled if r["id"].startswith(tree))

    for key in ("human_score", "judge_score"):
        assert mean_of(key, "solution") > mean_of(key, "starter")
