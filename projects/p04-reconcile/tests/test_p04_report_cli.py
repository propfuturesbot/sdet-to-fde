"""The deliverable: the Markdown and JSON report, written by the command line."""

from __future__ import annotations

import json

import pytest
from reconcile.cli import main
from reconcile.reconcile import MATCH_RULE, reconcile
from reconcile.report import to_json, to_markdown


def _paths(golden):
    helpdesk, billing = golden
    return [p.label.removeprefix("SQLite ") for p in (helpdesk, billing)]


def test_report_shows_every_step_with_evidence(golden):
    md = to_markdown(reconcile(*golden))
    for heading in ("## Summary", "## Step 1", "## Step 2", "## Step 3", "### Remaining differences"):
        assert heading in md
    assert MATCH_RULE in md
    assert "| acc_0001 | 2026-11-04 | 0 | 1 | billing only |" in md


def test_report_is_the_same_every_run(golden):
    assert to_markdown(reconcile(*golden)) == to_markdown(reconcile(*golden))


def test_cli_writes_markdown_and_json(golden, tmp_path, capsys):
    helpdesk, billing = _paths(golden)
    out = tmp_path / "report.md"
    main(["--helpdesk", helpdesk, "--billing", billing, "--out", str(out)])
    data = json.loads(out.with_suffix(".json").read_text())
    assert data == json.loads(json.dumps(to_json(reconcile(*golden))))
    assert data["totals"]["helpdesk"] == 10
    assert len(data["raw_differences"]) == 6
    assert out.read_text().startswith("# Reconciliation")
    assert "6 differences at first sight" in capsys.readouterr().out


@pytest.mark.catches("timezone-drift")
def test_cli_exits_zero_when_everything_is_explained(golden, tmp_path):
    helpdesk, billing = _paths(golden)
    assert main(["--helpdesk", helpdesk, "--billing", billing, "--out", str(tmp_path / "r.md")]) == 0
    assert "**Every difference is explained.**" in (tmp_path / "r.md").read_text()
