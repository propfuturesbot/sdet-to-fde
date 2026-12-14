"""Project 10 fixtures: the tree under test, the real results files and the real Helios deliverables.

Everything is offline and fast: the results files in data/runs/ were replayed from project 5's recorded
model answers (`scripts/make_runs.sh`), and the package tests write small packages into tmp_path.
"""

from __future__ import annotations

import pytest
from _tree import use_tree


@pytest.hookimpl(trylast=True)
def pytest_configure(config: pytest.Config) -> None:
    """Put the chosen tree on sys.path. trylast: the root conftest turns --tree into SDET_TREE first."""
    use_tree(__file__)
