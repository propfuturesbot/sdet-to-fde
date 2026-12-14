"""The personal-data scanner: finds each kind, skips placeholders, never prints the full value."""

from __future__ import annotations

from pathlib import Path

from eval_runner.pii_scanner import mask, scan_paths, scan_text


def test_finds_every_kind_with_line_numbers() -> None:
    text = "ok line\nmail a.b@example.org, call (878)548-7670\norder ord_100055, card 4111 1111 1111 1111"
    found = [(f.line, f.kind) for f in scan_text(text, "prompt")]
    assert found == [(2, "EMAIL"), (2, "PHONE"), (3, "CARD"), (3, "ORDER")]


def test_a_card_is_not_also_reported_as_a_phone() -> None:
    assert [f.kind for f in scan_text("card 4111-1111-1111-1111")] == ["CARD"]


def test_placeholders_and_ordinary_numbers_are_not_hits() -> None:
    text = "[EMAIL_1] [PHONE_2] [ORDER_1] [CARD_1] ticket 10038, 27 agents, 429 errors, 2026-12-01T18:00:00Z"
    assert scan_text(text) == []


def test_masking_keeps_only_a_hint() -> None:
    assert mask("davidwilliams@example.com") == "d***@example.com"
    assert mask("ord_100055") == "o*********"


def test_scans_folders_recursively(tmp_path: Path) -> None:
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "app.log").write_text("line one\nleak 313-842-2978\n")
    (tmp_path / "prompt.txt").write_text("clean [PHONE_1]\n")
    [finding] = scan_paths([tmp_path])
    assert str(finding).endswith("app.log:2: PHONE 3***********")
