"""The field report: six sections, filled in, under a page."""

from __future__ import annotations

from handoff.field_report import MAX_WORDS, SECTIONS, check, template


def filled() -> str:
    return "# Field report\n\nFrom us, to product.\n\n" + "".join(f"## {h}\n\nDone.\n\n" for h in SECTIONS)


def test_p10_the_template_has_every_section_and_is_not_ready_to_send() -> None:
    text = template()
    assert all(f"## {heading}" in text for heading in SECTIONS)
    assert sum("placeholder left in" in p for p in check(text)) == len(SECTIONS) + 1


def test_p10_a_filled_report_is_ready() -> None:
    assert check(filled()) == []


def test_p10_missing_and_empty_sections_are_named() -> None:
    text = (
        filled()
        .replace("## Evidence\n\nDone.\n\n", "")
        .replace("## Who it affects\n\nDone.", "## Who it affects\n")
    )
    assert check(text) == ["empty section: Who it affects", "missing section: Evidence"]


def test_p10_a_report_over_a_page_is_sent_back() -> None:
    text = filled().replace("Done.", "word " * (MAX_WORDS // 6 + 5), 6)
    assert check(text)[-1].endswith(f"cut it to {MAX_WORDS} or fewer (one page)")


def test_p10_todo_in_code_is_not_a_placeholder() -> None:
    assert check(filled() + "```\nTODO: in a code sample\n```\n") == []
