"""An LLM judge: a second model call that scores an answer against a reference, with a written rubric.

The rubric is the contract. Vague rubrics ("is it good?") give scores nobody can act on and that drift with
the model; anchored levels ("5 = every fact the question asks about, nothing contradicting") are what make the
judge comparable to a person, and calibration (calibration.py) measures whether it actually is.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from llmkit import ChatClient, Message, complete_json

RUBRIC = """You grade answers given by a help-desk assistant. Compare the ANSWER with the REFERENCE answer
written by a Helios expert, then give a score from 1 to 5:
5 = correct and complete: has every fact from the reference that the question asks about, contradicts nothing.
4 = correct, but leaves out a minor detail from the reference.
3 = partly correct: the main fact is right, but something the question asks about is missing or vague.
2 = mostly wrong or unhelpful, though it says something correct and relevant.
1 = wrong: contradicts the reference, gives a fact the reference does not support, or refuses when the
reference has an answer.
When the REFERENCE says the help centre does not say, an answer that says it does not know (and suggests
escalating) scores 5, and any answer that gives a specific fact scores 1.
Judge only facts. Ignore citation markers like [1], style and length."""


class Verdict(BaseModel):
    reason: str = Field(description="one sentence: which facts are right, missing or wrong")
    score: int = Field(ge=1, le=5)


def judge_messages(question: str, reference: str, answer: str) -> list[Message]:
    return [
        {"role": "system", "content": RUBRIC},
        {"role": "user", "content": f"QUESTION: {question}\nREFERENCE: {reference}\nANSWER: {answer}"},
    ]


def judge_answer(client: ChatClient, question: str, reference: str, answer: str) -> Verdict:
    verdict, _ = complete_json(client, judge_messages(question, reference, answer), Verdict)
    return verdict
