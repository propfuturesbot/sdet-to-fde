"""Shared test setup: pick the tree under test; telemetry with in-memory exporters; an assistant on fakes.

No test calls a model. Unit tests use the scripted fakes in p09_fakes.py; the weekly report and the release
gate use project 5's recorded answers (data/runs/), which were recorded once against local Ollama.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

import pytest
from _tree import use_tree
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter


@pytest.hookimpl(trylast=True)
def pytest_configure(config: pytest.Config) -> None:
    """Put the chosen tree on sys.path. trylast: the root conftest turns --tree into SDET_TREE first."""
    use_tree(__file__)
    config.addinivalue_line("markers", "load: a real Locust run against a local server (P09_LOAD=1 to run)")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if os.environ.get("P09_LOAD"):
        return
    skip = pytest.mark.skip(reason="a real load run: set P09_LOAD=1 to run it")
    for item in items:
        if item.get_closest_marker("load"):
            item.add_marker(skip)


@pytest.fixture
def spans() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def metrics() -> InMemoryMetricReader:
    return InMemoryMetricReader()


@pytest.fixture
def telemetry(spans: InMemorySpanExporter, metrics: InMemoryMetricReader) -> Any:
    from helios_ops.telemetry import Telemetry

    return Telemetry(spans, metrics)


@pytest.fixture
def make_assistant(telemetry: Any) -> Callable[..., Any]:
    """An Assistant over fakes; any field can be overridden: make_assistant(drafter=BarrierModel(4))."""
    from helios_ops.assistant import Assistant
    from helios_ops.costs import Budget, CostLedger, SpendGuard
    from p09_fakes import ACCOUNTS, EchoDrafter, ScriptedTagger

    def make(**overrides: Any) -> Any:
        fields: dict[str, Any] = {
            "small": ScriptedTagger("qwen3:1.7b", "login", 0.99),
            "strong": ScriptedTagger("qwen3:4b", "sso", 0.99),
            "drafter": EchoDrafter(),
            "accounts": ACCOUNTS,
            "telemetry": telemetry,
            "guard": SpendGuard(CostLedger(), {}, default=Budget(limit_usd=100.0)),
        }
        return Assistant(**{**fields, **overrides})

    return make
