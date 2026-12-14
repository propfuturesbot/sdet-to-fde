"""Tasks for the eval runner: `python -m eval_runner run <golden> --task ticket_ai.evaluate:small`.

Each factory returns a function from a golden case's input to the answer to score (the label) and the model
calls it made. A ticket that gets no valid tag raises, and the eval runner counts it as a failure.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from eval_runner import TaskOutput

from ticket_ai.classify import classify
from ticket_ai.models import CASSETTES, client_for, small_model, strong_model
from ticket_ai.routing import Router
from ticket_ai.tickets import Ticket

Task = Callable[[dict[str, Any]], TaskOutput]
GOLDEN_CASSETTE = CASSETTES / "golden.jsonl"


def _single(model: str) -> Task:
    client = client_for(model, GOLDEN_CASSETTE)

    def task(case_input: dict[str, Any]) -> TaskOutput:
        tag, result = classify(client, Ticket(**case_input))
        return TaskOutput(tag.label, [result])

    return task


def small() -> Task:
    return _single(small_model())


def strong() -> Task:
    return _single(strong_model())


def routed() -> Task:
    router = Router(client_for(small_model(), GOLDEN_CASSETTE), client_for(strong_model(), GOLDEN_CASSETTE))

    def task(case_input: dict[str, Any]) -> TaskOutput:
        answer = router.classify(Ticket(**case_input))
        return TaskOutput(answer.tag.label, list(answer.calls))

    return task
