"""The redactor: every kind of personal data masked, the same value the same placeholder, restored exactly."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from eval_runner.pii_scanner import scan_text
from ticket_ai.redact import Redactor, redact


@pytest.mark.parametrize(
    ("text", "placeholder"),
    [
        ("write to jane.doe+help@example.org please", "[EMAIL_1]"),
        ("call 313-842-2978", "[PHONE_1]"),
        ("call (789)268-2263x8930", "[PHONE_1]"),
        ("call 001-596-847-0673x384", "[PHONE_1]"),
        ("call +1-604-366-0971x1997", "[PHONE_1]"),
        ("call 872.443.2044x83926", "[PHONE_1]"),
        ("call 2902730219", "[PHONE_1]"),
        ("refund ord_100055 now", "[ORDER_1]"),
        ("card 4111 1111 1111 1111 charged", "[CARD_1]"),
        ("card 4111-1111-1111-1111 charged", "[CARD_1]"),
    ],
)
def test_each_kind_is_masked(text: str, placeholder: str) -> None:
    out = redact(text)
    assert placeholder in out
    assert scan_text(out) == []


def test_ordinary_numbers_are_left_alone() -> None:
    text = "Our team of 27 agents, attachments over 10 MB, ticket 10038, API answers 429 since 2026-11-30."
    assert redact(text) == text


def test_same_value_same_placeholder_and_restore_round_trips() -> None:
    r = Redactor()
    text = "ord_100055 twice: ord_100055, and ord_100056. Mail a@example.com or b@example.com."
    out = r.redact(text)
    assert out == "[ORDER_1] twice: [ORDER_1], and [ORDER_2]. Mail [EMAIL_1] or [EMAIL_2]."
    assert r.restore(out) == text


def test_names_are_masked_and_restored() -> None:
    r = Redactor(names=["Dana Whitfield", "Northwind Traders"])
    out = r.redact("Dana Whitfield from Northwind Traders says Dana Whitfield cannot log in.")
    assert out == "[NAME_1] from [NAME_2] says [NAME_1] cannot log in."
    restored = r.restore("[NAME_1] at [NAME_2] is locked out.")
    assert restored == "Dana Whitfield at Northwind Traders is locked out."


def test_restore_leaves_unknown_placeholders() -> None:
    assert Redactor().restore("mail [EMAIL_9]") == "mail [EMAIL_9]"


def test_restore_stream_handles_placeholders_split_across_chunks() -> None:
    r = Redactor()
    r.redact("refund ord_100055 for a@example.com")
    chunks = ["Refund [ORD", "ER_1] to [", "EMAIL_1]", " [today]."]
    assert "".join(r.restore_stream(chunks)) == "Refund ord_100055 to a@example.com [today]."


def test_scanner_and_redactor_agree_on_the_golden_set(golden_path: Path) -> None:
    """The scanner (testkit) uses the redactor's patterns: raw tickets are flagged, redacted ones clean."""
    for line in golden_path.read_text(encoding="utf-8").splitlines():
        ticket = json.loads(line)["input"]
        r = Redactor()
        clean = r.redact(ticket["body"])
        kinds = {placeholder[1:].split("_")[0] for placeholder in r.mapping}
        assert {f.kind for f in scan_text(ticket["body"])} == kinds
        assert scan_text(clean) == []
        assert r.restore(clean) == ticket["body"]


def test_presidio_finds_the_same_kinds() -> None:
    pytest.importorskip("presidio_analyzer")
    from ticket_ai.with_presidio import presidio_redact

    out, mapping = presidio_redact("Mail jane.doe@example.org about card 4111 1111 1111 1111.")
    assert "jane.doe@example.org" not in out and "[EMAIL_1]" in mapping
