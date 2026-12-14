"""Reading Markdown: links and headings outside code, GitHub's anchors, an index's one-line summary."""

from __future__ import annotations

from handoff.markdown import Link, headings, links, slug, summary

DOC = """# Runbook

How to run it. More detail follows.

## Start

Run [the sync](../p03/README.md) and see ![chart](evidence.svg "the chart") or <https://example.com>.
`[not a link](x.md)` and [web](https://example.com/a#b).

```bash
# not a heading
echo "[not a link](y.md)"
```

## Roll back ##
"""


def test_p10_links_outside_code_with_their_lines() -> None:
    assert links(DOC) == [
        Link("../p03/README.md", 7),
        Link("evidence.svg", 7),
        Link("https://example.com/a#b", 8),
    ]
    assert [link.external for link in links(DOC)] == [False, False, True]


def test_p10_headings_skip_code_and_closing_hashes() -> None:
    assert headings(DOC) == ["Runbook", "Start", "Roll back"]


def test_p10_slugs_match_github_anchors() -> None:
    assert slug("Roll back") == "roll-back"
    assert slug("What we ask the product team?") == "what-we-ask-the-product-team"
    assert slug("Step 1: totals") == "step-1-totals"


def test_p10_the_summary_is_the_first_sentence_after_the_title() -> None:
    assert summary(DOC) == "How to run it."
    assert summary("# Empty\n") == ""
