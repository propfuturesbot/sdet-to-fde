"""One trace per request, metrics per model call, a JSON log line that leads to the trace, and no customer
text in any of them."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

import pytest
from helios_ops.telemetry import JsonFormatter
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode
from p09_fakes import BrokenModel, ScriptedTagger

from llmkit import LLMError

SUBJECT, BODY = "Okta sign-in loops", "Our SSO with Okta sends people back to the login page. jo@example.com"


def points(reader: InMemoryMetricReader, name: str) -> list[tuple[dict[str, Any], float]]:
    data = reader.get_metrics_data()
    assert data is not None
    return [
        (dict(p.attributes or {}), getattr(p, "value", None) or getattr(p, "sum", 0.0))
        for rm in data.resource_metrics
        for sm in rm.scope_metrics
        for metric in sm.metrics
        if metric.name == name
        for p in metric.data.data_points
    ]


def test_an_escalated_tag_is_one_trace_with_a_span_per_model_call(
    make_assistant: Callable[..., Any], spans: InMemorySpanExporter
) -> None:
    assistant = make_assistant(small=ScriptedTagger("qwen3:1.7b", "login", 0.6))
    tagged = assistant.tag("acc_0001", SUBJECT, BODY)

    assert (tagged.label, tagged.escalated) == ("sso", True)
    by_name = {s.name: s for s in spans.get_finished_spans()}
    assert set(by_name) == {"tag", "chat qwen3:1.7b", "chat qwen3:4b"}
    root = by_name["tag"]
    for child in ("chat qwen3:1.7b", "chat qwen3:4b"):
        span = by_name[child]
        assert span.context is not None and root.context is not None
        assert span.context.trace_id == root.context.trace_id
        assert span.parent is not None and span.parent.span_id == root.context.span_id
    strong = by_name["chat qwen3:4b"].attributes or {}
    assert strong["gen_ai.usage.input_tokens"] == 600
    assert strong["gen_ai.usage.output_tokens"] == 300
    assert strong["helios.cost_usd"] == pytest.approx((600 * 3.0 + 300 * 15.0) / 1e6)
    assert (root.attributes or {})["helios.escalated"] is True


def test_no_customer_text_in_spans(make_assistant: Callable[..., Any], spans: InMemorySpanExporter) -> None:
    make_assistant().tag("acc_0001", SUBJECT, BODY)
    attributes = " ".join(str(v) for s in spans.get_finished_spans() for v in (s.attributes or {}).values())
    assert "Okta" not in attributes and "example.com" not in attributes


def test_metrics_count_calls_tokens_and_cost_by_model(
    make_assistant: Callable[..., Any], metrics: InMemoryMetricReader
) -> None:
    assistant = make_assistant()
    assistant.tag("acc_0001", SUBJECT, BODY)
    assistant.draft("acc_0002", "How do I reset my password?")
    assistant.draft("acc_0002", "How do I reset my password?")  # a cache hit: no model call

    calls = {(a["feature"], a["model"]): v for a, v in points(metrics, "llm.calls")}
    assert calls == {("tag", "qwen3:1.7b"): 1, ("draft", "qwen3:4b"): 1}
    tokens = {(a["model"], a["direction"]): v for a, v in points(metrics, "llm.tokens")}
    assert tokens[("qwen3:4b", "output")] == 80
    lookups = {a["hit"]: v for a, v in points(metrics, "cache.lookups")}
    assert lookups == {False: 1, True: 1}
    assert sum(v for _, v in points(metrics, "llm.cost")) == pytest.approx(
        (600 * 0.15 + 300 * 0.60) / 1e6 + (150 * 3.0 + 80 * 15.0) / 1e6
    )


def test_a_failed_call_is_counted_marked_and_raised(
    make_assistant: Callable[..., Any], spans: InMemorySpanExporter, metrics: InMemoryMetricReader
) -> None:
    assistant = make_assistant(drafter=BrokenModel())
    with pytest.raises(LLMError):
        assistant.draft("acc_0001", "Where are my invoices?")
    [call] = [s for s in spans.get_finished_spans() if s.name.startswith("chat")]
    assert call.status.status_code is StatusCode.ERROR
    assert [v for _, v in points(metrics, "llm.errors")] == [1]
    assert assistant.guard.ledger.spent("acc_0001") == 0.0  # the reservation was released, nothing booked


def test_the_log_line_is_json_with_the_trace_id(
    make_assistant: Callable[..., Any], spans: InMemorySpanExporter, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="helios_ops.calls"):
        make_assistant().draft("acc_0003", "Who can see internal notes?")
    [record] = [r for r in caplog.records if r.name == "helios_ops.calls"]
    line = json.loads(JsonFormatter().format(record))
    [call] = [s for s in spans.get_finished_spans() if s.name.startswith("chat")]
    assert call.context is not None
    assert line["trace_id"] == format(call.context.trace_id, "032x")
    assert (line["customer"], line["feature"], line["model"]) == ("acc_0003", "draft", "qwen3:4b")
    assert "internal notes" not in json.dumps(line)
