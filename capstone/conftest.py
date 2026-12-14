"""Capstone test setup: put the customer system (quillfield) and the reference solution (exception_desk) on
sys.path, so `uv run pytest -q capstone` works with no install step and no change to the workspace."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).parent
for src in (HERE / "quillfield" / "src", HERE / "reference-solution" / "src"):
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "planted(name): the test detects a problem planted in Quillfield (see quillfield/PLANTED.md)",
    )
