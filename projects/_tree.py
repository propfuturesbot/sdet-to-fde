"""Put one project tree (solution or starter, from --tree / SDET_TREE) on sys.path. Used by each project's
tests/conftest.py:  `use_tree(__file__)`."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _requested_tree() -> str:
    """--tree from the command line wins: a project's conftest can load before the root conftest's
    pytest_configure has copied the option into SDET_TREE (when pytest is pointed at one project)."""
    args = sys.argv
    for i, arg in enumerate(args):
        if arg == "--tree" and i + 1 < len(args):
            return args[i + 1]
        if arg.startswith("--tree="):
            return arg.split("=", 1)[1]
    return os.environ.get("SDET_TREE", "solution")


def use_tree(conftest_file: str) -> Path:
    project = Path(conftest_file).resolve().parents[1]
    tree = _requested_tree()
    src = project / tree / "src"
    if not src.is_dir():
        raise RuntimeError(f"{project.name} has no {tree}/src")
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
    return src
