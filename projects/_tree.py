"""Put one project tree (solution or starter, from --tree / SDET_TREE) on sys.path. Used by each project's
tests/conftest.py:  `use_tree(__file__)`."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def use_tree(conftest_file: str) -> Path:
    project = Path(conftest_file).resolve().parents[1]
    tree = os.environ.get("SDET_TREE", "solution")
    src = project / tree / "src"
    if not src.is_dir():
        raise RuntimeError(f"{project.name} has no {tree}/src")
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
    return src
