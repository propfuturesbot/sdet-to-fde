"""llmkit without a network: fake transports stand in for the model server."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from pydantic import BaseModel

from llmkit import (
    CassetteMiss,
    HashingEmbedder,
    OpenAICompatibleClient,
    ReplayClient,
    StructuredOutputError,
    complete_json,
    cosine,
    strip_thinking,
)


def chat_transport(*replies: str) -> httpx.MockTransport:
    """Answers each POST /chat/completions with the next reply."""
    queue = list(replies)

    def handle(request: httpx.Request) -> httpx.Response:
        text = queue.pop(0)
        return httpx.Response(
            200,
            json={
                "model": "fake",
                "choices": [{"message": {"role": "assistant", "content": text}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 3},
            },
        )

    return httpx.MockTransport(handle)


def client(*replies: str) -> OpenAICompatibleClient:
    return OpenAICompatibleClient("http://model", "fake", transport=chat_transport(*replies))


def test_chat_returns_text_tokens_and_latency() -> None:
    result = client("<think>pondering</think>Billing").chat([{"role": "user", "content": "tag it"}])
    assert (result.text, result.input_tokens, result.output_tokens) == ("Billing", 12, 3)
    assert result.latency_ms >= 0


def test_strip_thinking_keeps_only_the_answer() -> None:
    assert strip_thinking("<think>a\nb</think>\n answer") == "answer"


def test_stream_yields_deltas_and_hides_thinking() -> None:
    chunks = ["<think>hm", "m</think>Hel", "lo"]
    body = "".join(f"data: {json.dumps({'choices': [{'delta': {'content': c}}]})}\n\n" for c in chunks)
    transport = httpx.MockTransport(lambda r: httpx.Response(200, text=body + "data: [DONE]\n\n"))
    out = OpenAICompatibleClient("http://m", "fake", transport=transport).stream(
        [{"role": "user", "content": "x"}]
    )
    assert "".join(out) == "Hello"


class Tag(BaseModel):
    label: str
    confidence: float


def test_complete_json_validates_and_repairs_once() -> None:
    tag, result = complete_json(client("not json", '{"label": "billing", "confidence": 0.9}'), [], Tag)
    assert tag == Tag(label="billing", confidence=0.9)
    assert result.output_tokens == 3


def test_complete_json_gives_up_with_the_raw_text() -> None:
    with pytest.raises(StructuredOutputError) as err:
        complete_json(client("nope", "still nope"), [], Tag)
    assert err.value.raw == "still nope"


def test_record_then_replay_without_the_model(tmp_path: Path) -> None:
    tape = tmp_path / "tape.jsonl"
    messages = [{"role": "user", "content": "hello"}]
    recorded = ReplayClient(tape, client("hi there"), mode="record").chat(messages)  # type: ignore[arg-type]
    replayed = ReplayClient(tape, None, mode="replay", model="fake").chat(messages)  # type: ignore[arg-type]
    assert replayed.text == recorded.text == "hi there"


def test_replay_miss_is_loud(tmp_path: Path) -> None:
    with pytest.raises(CassetteMiss):
        ReplayClient(tmp_path / "empty.jsonl", None, mode="replay", model="fake").chat(
            [{"role": "user", "content": "new prompt"}]
        )


def test_hashing_embedder_is_deterministic_and_puts_shared_words_close() -> None:
    e = HashingEmbedder(dim=256)
    refund, refund2, sso = e.embed(
        ["refund for my order", "order refund please", "configure SAML single sign-on"]
    )
    assert cosine(refund, refund2) > cosine(refund, sso)
    assert cosine(refund, e.embed(["refund for my order"])[0]) == pytest.approx(1.0)
