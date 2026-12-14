"""Observability for every model call: a trace span, metrics and one structured log line.

The three signals answer different questions:
- **metrics** (counters, histograms) say *that* something is wrong: error rate up, p95 latency up, spend up.
  They are cheap because they aggregate, which is also why their attributes must have few values: model,
  feature and customer (60 accounts) are fine; a ticket id or a user id would make one time series per
  request (unbounded cardinality) and those go in traces and logs instead.
- **traces** say *where*: one request is one trace, and each step (cache lookup, budget check, small model,
  strong model) is a span with its own duration.
- **logs** say *what exactly*: one JSON line per call, with the trace id, so a log line leads to its trace.

Spans and logs carry ids, models, tokens and cost, never prompt or answer text: the text holds customer data
and telemetry is copied to more places (vendors, dashboards, laptops) than any database.

Span attributes follow OpenTelemetry's GenAI conventions (`gen_ai.request.model`, `gen_ai.usage.*`).
`Telemetry` builds its own providers instead of setting the global ones, so each test gets a clean pair with
in-memory exporters and production passes an OTLP exporter.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass

from opentelemetry import trace
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import MetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter
from opentelemetry.trace import Span, StatusCode

from llmkit import ChatResult

log = logging.getLogger("helios_ops.calls")


@dataclass(frozen=True)
class CallEvent:
    """One finished model call: what alerts and reports are computed from."""

    t: float
    feature: str
    customer: str
    model: str
    latency_ms: float
    input_tokens: int
    output_tokens: int
    cost_usd: float
    error: bool
    trace_id: str


@dataclass
class CallRecord:
    """Filled in by the caller inside `Telemetry.model_call` once the answer is back."""

    result: ChatResult | None = None
    cost_usd: float = 0.0


class JsonFormatter(logging.Formatter):
    """One JSON object per line: machines search logs, people read them through a query."""

    def format(self, record: logging.LogRecord) -> str:
        body = {
            "ts": round(record.created, 3),
            "level": record.levelname.lower(),
            "logger": record.name,
            "msg": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        return json.dumps(body, ensure_ascii=False)


class Telemetry:
    def __init__(
        self,
        span_exporter: SpanExporter | None = None,
        metric_reader: MetricReader | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        resource = Resource.create({"service.name": "helios-assistant"})
        self.tracer_provider = TracerProvider(resource=resource)
        if span_exporter is not None:
            self.tracer_provider.add_span_processor(SimpleSpanProcessor(span_exporter))
        readers = [metric_reader] if metric_reader is not None else []
        self.meter_provider = MeterProvider(metric_readers=readers, resource=resource)
        self.tracer = self.tracer_provider.get_tracer("helios_ops")
        meter = self.meter_provider.get_meter("helios_ops")
        self.calls = meter.create_counter("llm.calls", unit="1", description="model calls")
        self.errors = meter.create_counter("llm.errors", unit="1", description="failed model calls")
        self.latency = meter.create_histogram("llm.latency", unit="ms", description="model call latency")
        self.tokens = meter.create_counter("llm.tokens", unit="token", description="tokens in and out")
        self.cost = meter.create_counter("llm.cost", unit="USD", description="what the calls cost")
        self.cache_lookups = meter.create_counter("cache.lookups", unit="1", description="by hit=true|false")
        self.clock = clock
        self.listeners: list[Callable[[CallEvent], None]] = []

    def start_request(self, feature: str, customer: str) -> Span:
        """The root span of one request. Not made "current": a streamed response is produced across many
        worker-thread hops, so its spans are linked by passing this span as `parent` explicitly."""
        span = self.tracer.start_span(feature)
        span.set_attribute("helios.feature", feature)
        span.set_attribute("helios.customer", customer)
        return span

    @contextmanager
    def request(self, feature: str, customer: str) -> Iterator[Span]:
        span = self.start_request(feature, customer)
        try:
            yield span
        finally:
            span.end()

    def cache_lookup(self, feature: str, hit: bool, span: Span) -> None:
        span.set_attribute("helios.cache.hit", hit)
        self.cache_lookups.add(1, {"feature": feature, "hit": hit})

    @contextmanager
    def model_call(self, feature: str, customer: str, model: str, parent: Span) -> Iterator[CallRecord]:
        """Wrap one model call. The span is written when the call ends, with the call's real start time; a
        raised error is counted, marked on the span and re-raised."""
        record = CallRecord()
        started_ns = time.time_ns()
        try:
            yield record
        except Exception as exc:
            self._finish(feature, customer, model, record, started_ns, parent, error=type(exc).__name__)
            raise
        self._finish(feature, customer, model, record, started_ns, parent, error=None)

    def _finish(
        self,
        feature: str,
        customer: str,
        model: str,
        record: CallRecord,
        started_ns: int,
        parent: Span,
        error: str | None,
    ) -> None:
        result = record.result
        if result is None and error is None:
            raise RuntimeError("model_call finished without a result")
        attrs = {"feature": feature, "customer": customer, "model": model}
        span = self.tracer.start_span(
            f"chat {model}", context=trace.set_span_in_context(parent), start_time=started_ns
        )
        span.set_attribute("gen_ai.operation.name", "chat")
        span.set_attribute("gen_ai.request.model", model)
        self.calls.add(1, attrs)
        if error is not None or result is None:
            span.set_status(StatusCode.ERROR, error)
            self.errors.add(1, attrs)
            result = ChatResult(text="", model=model)
        else:
            span.set_attribute("gen_ai.response.model", result.model)
            span.set_attribute("gen_ai.usage.input_tokens", result.input_tokens)
            span.set_attribute("gen_ai.usage.output_tokens", result.output_tokens)
            span.set_attribute("helios.cost_usd", record.cost_usd)
            self.latency.record(result.latency_ms, attrs)
            self.tokens.add(result.input_tokens, {**attrs, "direction": "input"})
            self.tokens.add(result.output_tokens, {**attrs, "direction": "output"})
            self.cost.add(record.cost_usd, attrs)
        span.end()
        event = CallEvent(
            t=self.clock(),
            feature=feature,
            customer=customer,
            model=result.model,
            latency_ms=result.latency_ms,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cost_usd=record.cost_usd,
            error=error is not None,
            trace_id=format(span.get_span_context().trace_id, "032x"),
        )
        log.log(logging.WARNING if error else logging.INFO, "model call", extra={"fields": asdict(event)})
        for listener in self.listeners:
            listener(event)
