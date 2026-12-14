"""Paths the tests share (a module of its own: `conftest` is a different module in every project)."""

from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
REPO = PROJECT.parents[1]
P06 = REPO / "projects" / "p06-rag"
HELP_CENTRE = REPO / "helios" / "src" / "helios" / "help_centre"
