"""Parsing on its own: each document type, the pricing table, metadata and the parser report."""

from __future__ import annotations

from datetime import date

import pytest
from helios_rag.chunk import chunk_by_structure
from helios_rag.parse import INTERNAL, PUBLIC, parse_report, table_to_markdown
from rag_eval import Expectation, check_parsed

PRICING = "pricing-and-plans.pdf"


@pytest.mark.catches("table-flattened")
def test_p06_pricing_table_keeps_rows_and_columns(docs) -> None:
    text = docs[PRICING].text
    assert "| Team | $49 | $39 | Up to 50 | 10,000 |" in text
    assert "Price per agent per month / Billed annually" in text


@pytest.mark.catches("table-flattened")
def test_p06_pdf_tables_pass_the_parser_checks(docs) -> None:
    expectations = [
        Expectation(PRICING, min_headings=2, min_tables=2, must_contain=("| Business | $99 | $79 |",)),
        Expectation(
            "sla-by-plan.pdf", min_headings=3, min_tables=3, must_contain=("| High | 12 business hours",)
        ),
    ]
    pdfs = {slug: doc.text for slug, doc in docs.items() if slug.endswith(".pdf")}
    assert check_parsed(pdfs, expectations) == []


def cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip("|").split("|")]


@pytest.mark.catches("table-flattened")
def test_p06_the_chunk_with_a_price_still_says_which_price_it_is(docs) -> None:
    """Find the $39 in the chunks that would reach a prompt: its column header must say "Billed annually"."""
    (chunk,) = [c for c in chunk_by_structure(docs[PRICING]) if "$39" in c.text]
    lines = chunk.text.splitlines()
    header = next(line for line in lines if line.startswith("| Plan"))
    row = next(line for line in lines if "$39" in line)
    assert cells(header)[cells(row).index("$39")] == "Price per agent per month / Billed annually"


@pytest.mark.catches("table-flattened")
def test_p06_parser_report_has_no_warnings(corpus) -> None:
    assert [(r.slug, r.warnings) for r in parse_report(corpus) if r.warnings] == []


def test_p06_html_articles_pass_the_parser_checks(docs) -> None:
    html = {slug: doc.text for slug, doc in docs.items() if not slug.endswith(".pdf")}
    expectations = [
        Expectation("plans-overview", min_tables=1, must_contain=("| Team | $49 | $39 |",)),
        Expectation("refund-policy", min_headings=3, must_contain=("full refund within 30 days",)),
    ]
    assert len(html) == 47
    assert check_parsed(html, expectations, min_chars=300) == []


def test_p06_html_keeps_headings_lists_and_metadata(docs) -> None:
    doc = docs["refund-policy"]
    assert (doc.title, doc.updated_at, doc.version, doc.url) == (
        "Refund policy",
        date(2026, 3, 1),
        3,
        "/help/refund-policy",
    )
    assert "## The 30-day window" in doc.text
    assert "- Monthly renewal charges (the second and later monthly payments)." in doc.text
    assert doc.audience == PUBLIC


def test_p06_internal_articles_are_marked_and_have_no_public_url(docs) -> None:
    doc = docs["goodwill-refunds-playbook"]
    assert (doc.audience, doc.url) == (INTERNAL, None)


def test_p06_pdf_versions_and_dates_come_from_the_name_and_first_page(docs) -> None:
    assert (docs["refund-policy-v3.pdf"].version, docs["refund-policy-v3.pdf"].updated_at) == (
        3,
        date(2026, 3, 1),
    )
    assert (docs["refund-policy-v2.pdf"].version, docs["refund-policy-v2.pdf"].updated_at) == (
        2,
        date(2024, 6, 1),
    )
    assert docs[PRICING].url == "/help/files/pricing-and-plans.pdf"


def test_p06_merged_header_cells_become_one_header_row() -> None:
    grid = [["Plan", "Price", None], [None, "Monthly", "Annual"], ["Team", "$49", "$39"]]
    assert table_to_markdown(grid, header_rows=2) == (
        "| Plan | Price / Monthly | Price / Annual |\n| --- | --- | --- |\n| Team | $49 | $39 |"
    )
