"""The command line, in replay: no model and no network."""

from __future__ import annotations

import pytest
from helios_rag.cli import main


def test_p06_cli_report_lists_every_document(capsys: pytest.CaptureFixture[str]) -> None:
    main(["report"])
    out = capsys.readouterr().out
    assert "pricing-and-plans.pdf" in out
    assert len(out.splitlines()) == 1 + 53


def test_p06_cli_answers_a_question_with_a_source_link(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("LLM_MODE", "replay")
    main(["ask", "How long is a Helios API access token valid?"])
    out = capsys.readouterr().out
    assert "900 seconds" in out
    assert "http://localhost:8000/help/api-getting-started" in out
