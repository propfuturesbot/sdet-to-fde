"""Put this project's tree (for its scope paths) and the scope checklist from testkit on sys.path.

`use_tree` runs in pytest_configure, not at import: when pytest is given this directory on the command line it
imports this conftest before the root conftest has copied --tree into SDET_TREE, so an import-time call would
always pick the solution tree.
"""

import os
import sys
from pathlib import Path

import pytest
from _tree import use_tree

CHECKLIST_SRC = Path(__file__).resolve().parents[3] / "testkit" / "scope_checklist" / "src"


def pytest_configure(config: pytest.Config) -> None:
    os.environ["SDET_TREE"] = config.getoption("--tree")
    use_tree(__file__)
    if str(CHECKLIST_SRC) not in sys.path:
        sys.path.insert(0, str(CHECKLIST_SRC))
