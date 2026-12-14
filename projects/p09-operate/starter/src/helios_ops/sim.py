"""Stand-in models built from real recordings, for the simulated week and the load test.

- `RecordedTagModel` answers project 5's golden tickets with the labels, token counts and latencies its real
  models gave (the eval runs in data/runs/). The small model reports high confidence exactly on the tickets
  the real router kept, so routing decisions match the recorded routed run.
- `RecordedDrafter` writes a templated draft from the account facts in its prompt, with the token counts and
  latencies of project 5's six recorded qwen3:4b summaries, in turn.
- `SlowStreamModel` really sleeps (time to first token, then per chunk): a model stand-in for load tests.

None of them calls a model, so everything built on them is free and repeatable.
"""

from __future__ import annotations

import itertools
import json
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from eval_runner import load_golden, load_run

from llmkit import ChatResult, Message

PROJECT = Path(__file__).resolve().parents[3]
RUNS = PROJECT / "data" / "runs"
GOLDEN = PROJECT.parent / "p05-classify" / "data" / "golden.jsonl"
DRAFT_CALLS = PROJECT / "data" / "recorded_draft_calls.jsonl"
SMALL, STRONG = "qwen3:1.7b", "qwen3:4b"


def _user_text(messages: list[Message]) -> str:
    return next(str(m.get("content", "")) for m in messages if m.get("role") == "user")


class RecordedTagModel:
    def __init__(self, model: str, answers: dict[str, ChatResult]) -> None:
        self.model = model
        self.answers = answers

    def chat(self, messages: list[Message], **_: Any) -> ChatResult:
        return self.answers[_user_text(messages)]

    def stream(self, messages: list[Message], **_: Any) -> Iterator[str]:
        yield self.chat(messages).text


@dataclass(frozen=True)
class GoldenTicket:
    case_id: str
    account_id: str
    subject: str
    body: str
    expected: str


def golden_tickets(path: Path = GOLDEN) -> list[GoldenTicket]:
    return [
        GoldenTicket(
            c.id, str(c.input["account_id"]), str(c.input["subject"]), str(c.input["body"]), c.expected
        )
        for c in load_golden(path)
    ]


def recorded_taggers(runs: Path = RUNS, golden: Path = GOLDEN) -> tuple[RecordedTagModel, RecordedTagModel]:
    """The small and strong models of project 5, as recorded on its golden set."""
    small_run, strong_run, routed_run = (
        {c.id: c for c in load_run(runs / f"{name}.json").cases} for name in ("small", "strong", "routed")
    )
    small: dict[str, ChatResult] = {}
    strong: dict[str, ChatResult] = {}
    for t in golden_tickets(golden):
        text = f"{t.subject}\n\n{t.body}"
        kept = STRONG not in routed_run[t.case_id].models
        for answers, case, model, confidence in (
            (small, small_run[t.case_id], SMALL, 0.99 if kept else 0.5),
            (strong, strong_run[t.case_id], STRONG, 0.99),
        ):
            answers[text] = ChatResult(
                text=json.dumps({"label": case.outputs[0], "confidence": confidence}),
                model=model,
                input_tokens=case.input_tokens,
                output_tokens=case.output_tokens,
                latency_ms=case.latency_ms,
            )
    return RecordedTagModel(SMALL, small), RecordedTagModel(STRONG, strong)


_FACTS = re.compile(r"plan (?P<plan>\w+), first-response SLA (?P<sla>\d+) hours, refund window (?P<days>\d+)")


class RecordedDrafter:
    def __init__(self, calls_path: Path = DRAFT_CALLS) -> None:
        self.model = STRONG
        lines = calls_path.read_text(encoding="utf-8").splitlines()
        self._calls = itertools.cycle([json.loads(line) for line in lines if line.strip()])

    def chat(self, messages: list[Message], **_: Any) -> ChatResult:
        facts = _FACTS.search(str(messages[0].get("content", "")))
        plan, sla, days = (facts["plan"], facts["sla"], facts["days"]) if facts else ("your", "24", "30")
        text = (
            f"Thanks for getting in touch. On the {plan} plan we answer within {sla} hours, and refunds can "
            f"be requested within {days} days of the charge. I have looked into your question and will "
            "follow up."
        )
        call = next(self._calls)
        return ChatResult(text=text, **call)

    def stream(self, messages: list[Message], **_: Any) -> Iterator[str]:
        for word in self.chat(messages).text.split(" "):
            yield word + " "


class SlowStreamModel:
    """Waits `ttft_s` before the first chunk and `chunk_s` between chunks, like a model generating."""

    def __init__(
        self, ttft_s: float = 0.3, chunk_s: float = 0.02, words: int = 30, model: str = STRONG
    ) -> None:
        self.model = model
        self.ttft_s, self.chunk_s, self.words = ttft_s, chunk_s, words

    def chat(self, messages: list[Message], **_: Any) -> ChatResult:
        started = time.perf_counter()
        text = "".join(self.stream(messages))
        return ChatResult(text, self.model, 100, self.words, (time.perf_counter() - started) * 1000)

    def stream(self, messages: list[Message], **_: Any) -> Iterator[str]:
        time.sleep(self.ttft_s)
        for i in range(self.words):
            if i:
                time.sleep(self.chunk_s)
            yield f"word{i} "
