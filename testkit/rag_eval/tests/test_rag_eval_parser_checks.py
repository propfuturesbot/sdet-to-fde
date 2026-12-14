from __future__ import annotations

from rag_eval import Expectation, Finding, check_parsed

GOOD = "## Prices\n\n| Plan | Price |\n| --- | --- |\n| Team | $49 |\n" + "Some text. " * 30


def test_rag_eval_a_good_document_has_no_findings() -> None:
    assert (
        check_parsed({"p": GOOD}, [Expectation("p", min_headings=1, min_tables=1, must_contain=("$49",))])
        == []
    )


def test_rag_eval_a_flattened_table_is_reported() -> None:
    flat = "Plan Price Billed monthly Billed annually Team $49 $39 " * 10
    assert check_parsed({"p": flat}, [Expectation("p", min_tables=1, must_contain=("| Team |",))]) == [
        Finding("p", "0 tables, expected at least 1"),
        Finding("p", "missing '| Team |'"),
    ]


def test_rag_eval_short_text_artefacts_and_missing_documents() -> None:
    assert check_parsed({"p": "(cid:127) tiny"}, [Expectation("gone")]) == [
        Finding("p", "only 14 characters"),
        Finding("p", "extraction artefact '(cid:'"),
        Finding("gone", "document missing"),
    ]
