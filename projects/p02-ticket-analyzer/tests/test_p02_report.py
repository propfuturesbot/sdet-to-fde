"""Reports: the Markdown a person reads and the JSON a program reads carry the same numbers."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date
from pathlib import Path

from ticket_analyzer.load import load_backlog
from ticket_analyzer.report import table, to_json, to_markdown
from ticket_analyzer.summarise import summarise


def test_table() -> None:
    assert table(["A", "B"], [[1, "x"]]) == ["| A | B |", "|---|---|", "| 1 | x |"]


def test_markdown_has_the_headlines_and_sections(clean_csv: Path) -> None:
    text = to_markdown(summarise(load_backlog(clean_csv), as_of=date(2026, 12, 1)))
    assert text.startswith("# Helios ticket backlog")
    assert "- **5** tickets in the export." in text
    assert "- **3** waiting on the team: 2 open and 1 pending." in text
    assert "#4, is **61 days** old" in text
    for heading in (
        "### Status",
        "### Priority",
        "## Oldest open tickets",
        "## Accounts with the most tickets",
    ):
        assert heading in text
    assert "## Rejected rows" not in text


def test_markdown_lists_rejected_rows(write_csv: Callable[[list[str]], Path], good_row: str) -> None:
    path = write_csv(
        [good_row, "id,account_id,subject,status,priority,channel,language,created_at,updated_at,tags"]
    )
    text = to_markdown(summarise(load_backlog(path)))
    assert "| 3 | repeated header line |" in text


def test_json_round_trips(clean_csv: Path) -> None:
    summary = summarise(load_backlog(clean_csv), as_of=date(2026, 12, 1))
    assert json.loads(to_json(summary)) == summary
