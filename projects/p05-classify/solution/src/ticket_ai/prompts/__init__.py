"""Prompts are files, versioned like code: `classify.v1.md` is never edited once results depend on it; a
change is `classify.v2.md`, reviewed in a pull request and compared with v1 by the eval runner."""

from __future__ import annotations

from functools import cache
from pathlib import Path

PROMPTS = Path(__file__).parent


@cache
def load_prompt(name: str, version: str = "v1") -> str:
    path = PROMPTS / f"{name}.{version}.md"
    if not path.is_file():
        raise FileNotFoundError(f"no prompt {name} {version} (looked for {path.name})")
    return path.read_text(encoding="utf-8").strip()
