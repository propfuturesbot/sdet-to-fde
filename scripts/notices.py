"""Regenerate the Python package table in THIRD_PARTY_NOTICES.md from what uv actually installed.

Run after adding a dependency:  uv run python scripts/notices.py
"""

from __future__ import annotations

import importlib.metadata as md
import re
from pathlib import Path

NOTICES = Path(__file__).resolve().parents[1] / "THIRD_PARTY_NOTICES.md"
OWN = {"helios", "llmkit", "testkit", "sdet-to-fde"}
START, END = "<!-- packages:start -->", "<!-- packages:end -->"


def licence(dist: md.Distribution) -> str:
    meta = dist.metadata
    text = meta.get("License-Expression") or ""
    if not text:
        licence_classifiers = [c for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
        names = [c.split("::")[-1].strip() for c in licence_classifiers]
        first_line = (meta.get("License") or "").split("\n")[0]
        text = ", ".join(n for n in names if n != "OSI Approved") or first_line
    return re.sub(r"\s+", " ", text).strip()[:60] or "see upstream"


def table() -> str:
    rows = {}
    for dist in md.distributions():
        name = dist.metadata["Name"]
        if name and name.lower() not in OWN:
            rows[name.lower()] = f"| {name} | {dist.version} | {licence(dist)} |"
    return "\n".join(["| Package | Version | Licence |", "|---|---|---|", *(rows[k] for k in sorted(rows))])


def main() -> None:
    text = NOTICES.read_text()
    block = f"{START}\n{table()}\n{END}"
    text = re.sub(f"{re.escape(START)}.*?{re.escape(END)}", block, text, flags=re.DOTALL)
    NOTICES.write_text(text)


if __name__ == "__main__":
    main()
