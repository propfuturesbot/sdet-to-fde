"""Chunking: fixed windows with overlap, splitting by headings, and metadata on every chunk."""

from __future__ import annotations

from datetime import date

import pytest
from helios_rag.chunk import chunk_by_structure, chunk_fixed
from helios_rag.parse import Document


def make_doc(text: str) -> Document:
    return Document(
        slug="doc",
        title="A title",
        category="Billing and plans",
        updated_at=date(2026, 5, 1),
        version=2,
        audience="public",
        url="/help/doc",
        text=text,
    )


def test_p06_fixed_windows_overlap() -> None:
    chunks = chunk_fixed(make_doc("abcdefghij"), size=4, overlap=2)
    assert [c.text for c in chunks] == ["abcd", "cdef", "efgh", "ghij"]
    assert [c.id for c in chunks] == ["doc#0", "doc#1", "doc#2", "doc#3"]


def test_p06_overlap_must_be_smaller_than_the_window() -> None:
    with pytest.raises(ValueError):
        chunk_fixed(make_doc("abc"), size=4, overlap=4)


def test_p06_structure_gives_one_chunk_per_section() -> None:
    doc = make_doc("Intro line.\n\n## First\n\nOne.\n\n## Second\n\nTwo.")
    chunks = chunk_by_structure(doc)
    assert [(c.section, c.text) for c in chunks] == [
        ("", "Intro line."),
        ("First", "One."),
        ("Second", "Two."),
    ]


def test_p06_a_long_table_repeats_its_header_in_every_piece() -> None:
    rows = "\n".join(f"| row {i} | {i} |" for i in range(40))
    doc = make_doc(f"## Prices\n\n| Plan | Price |\n| --- | --- |\n{rows}")
    chunks = chunk_by_structure(doc, max_chars=200)
    assert len(chunks) > 1
    assert all(c.text.startswith("| Plan | Price |\n| --- | --- |") for c in chunks)
    assert sum(c.text.count("| row ") for c in chunks) == 40


def test_p06_every_chunk_carries_the_document_metadata() -> None:
    (chunk,) = chunk_by_structure(make_doc("## Only\n\nText."))
    assert (chunk.doc_slug, chunk.title, chunk.version, chunk.updated_at, chunk.url, chunk.audience) == (
        "doc",
        "A title",
        2,
        date(2026, 5, 1),
        "/help/doc",
        "public",
    )
    assert chunk.embed_text == "A title\nOnly\nText."


def test_p06_the_corpus_chunks_are_small_and_complete(corpus) -> None:
    chunks = [c for doc in corpus for c in chunk_by_structure(doc)]
    assert all(len(c.text) <= 1200 for c in chunks)
    assert {c.doc_slug for c in chunks} == {doc.slug for doc in corpus}
