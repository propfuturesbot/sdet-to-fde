"""Measure the extraction against a labelled golden set with the eval runner (testkit tool #5).

The golden set (data/golden.jsonl) holds every inbox message that reaches the model: one PRO, known to the
TMS. Each case's `expected` is JSON with the right code and new delivery date, and each field is scored on
its own, because they fail differently and cost differently (a wrong code can mean a wrong credit).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from eval_runner import Case, RunResult, TaskOutput, run_eval
from eval_runner.runner import Task

from exception_desk.extract import Email, extract
from llmkit import ChatClient


@dataclass(frozen=True)
class FieldMatch:
    """1.0 when one field of two JSON answers is equal: an eval_runner Scorer for structured output."""

    field: str

    @property
    def name(self) -> str:
        return self.field

    def score(self, expected: str, actual: str) -> float:
        try:
            return float(json.loads(expected)[self.field] == json.loads(actual)[self.field])
        except (json.JSONDecodeError, KeyError, TypeError):
            return 0.0  # "error: ..." outputs and malformed answers score zero


def load_inbox(path: Path) -> list[Email]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [Email(r["id"], r["received_at"], r["from"], r["subject"], r["body"]) for r in rows]


def extraction_task(client: ChatClient) -> Task:
    def task(fields: dict[str, str]) -> TaskOutput:
        report, result = extract(client, Email(**fields))
        date = report.new_delivery_date.isoformat() if report.new_delivery_date else None
        return TaskOutput(json.dumps({"code": report.code, "date": date}), calls=[result])

    return task


def evaluate(client: ChatClient, cases: Sequence[Case], name: str) -> RunResult:
    return run_eval(cases, extraction_task(client), [FieldMatch("code"), FieldMatch("date")], name=name)
