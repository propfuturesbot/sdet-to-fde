"""Structured output: ask for JSON, validate it with a Pydantic model, give the model one chance to fix it.

Valid JSON is not the same as a right answer (the course's eval runner checks that); this only guarantees the
shape, so the code after it never has to guess.
"""

from __future__ import annotations

import json

from pydantic import BaseModel, ValidationError

from llmkit.client import ChatClient, ChatResult, Message


class StructuredOutputError(ValueError):
    """The model could not produce valid output, even after a repair attempt."""

    def __init__(self, message: str, raw: str) -> None:
        super().__init__(message)
        self.raw = raw


def _parse[T: BaseModel](model_cls: type[T], text: str) -> T:
    start, end = text.find("{"), text.rfind("}")
    candidate = text[start : end + 1] if start != -1 and end > start else text
    return model_cls.model_validate(json.loads(candidate))


def complete_json[T: BaseModel](
    client: ChatClient, messages: list[Message], model_cls: type[T], *, repairs: int = 1
) -> tuple[T, ChatResult]:
    """Return the validated object and the last ChatResult (for cost and latency accounting)."""
    schema = json.dumps(model_cls.model_json_schema())
    convo: list[Message] = [
        *messages,
        {"role": "system", "content": f"Answer with one JSON object matching this JSON schema:\n{schema}"},
    ]
    result = client.chat(convo, json_mode=True)
    for attempt in range(repairs + 1):
        try:
            return _parse(model_cls, result.text), result
        except (json.JSONDecodeError, ValidationError) as exc:
            if attempt == repairs:
                raise StructuredOutputError(f"invalid structured output: {exc}", result.text) from exc
            convo = [
                *convo,
                {"role": "assistant", "content": result.text},
                {"role": "user", "content": f"That was not valid: {exc}. Reply with corrected JSON only."},
            ]
            result = client.chat(convo, json_mode=True)
    raise AssertionError("unreachable")
