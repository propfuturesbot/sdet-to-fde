"""Repo-wide pytest setup: which tree of each project to test, and proving seeded bugs.

Every project under projects/ has a `solution/` (correct) and a `starter/` (what the student starts from,
with the seeded bugs planted). Run the solution with plain `pytest`; run the starters with
`pytest projects --tree starter`.

A test that exists to catch a seeded bug is marked `@pytest.mark.catches("bug-name")`. Against the
solution it must pass. Against the starter it must FAIL: it becomes a strict xfail, so a seeded bug that
stops being caught breaks the build.
"""

from __future__ import annotations

import os

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--tree",
        default=os.environ.get("SDET_TREE", "solution"),
        choices=["solution", "starter"],
        help="which tree of each project to test (default: solution)",
    )


def pytest_configure(config: pytest.Config) -> None:
    os.environ["SDET_TREE"] = config.getoption("--tree")
    config.addinivalue_line(
        "markers", "catches(bug): the test catches a seeded bug; it must fail on the starter"
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--tree") != "starter":
        return
    for item in items:
        marker = item.get_closest_marker("catches")
        if marker:
            reason = f"catches the seeded bug: {marker.args[0]}"
            item.add_marker(pytest.mark.xfail(strict=True, reason=reason))
