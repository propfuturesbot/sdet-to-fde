"""No raw personal data reaches the model client or the logs: a spy client and the PII scanner prove it."""

from __future__ import annotations

import logging

import pytest
from eval_runner.pii_scanner import scan_text
from p05_fakes import PII_TICKET, PII_VALUES, FakeClient, tag_json
from ticket_ai.classify import classify
from ticket_ai.summarize import stream_summary, summarize


def test_classify_sends_only_redacted_text() -> None:
    spy = FakeClient(tag_json())
    classify(spy, PII_TICKET)
    sent = spy.sent_text()
    assert "[ORDER_1]" in sent and "[EMAIL_1]" in sent and "[PHONE_1]" in sent
    assert not any(value in sent for value in PII_VALUES)
    assert scan_text(sent) == []


def test_summaries_send_only_redacted_text_and_restore_the_answer() -> None:
    spy = FakeClient("The customer wants the refund for [ORDER_1]; reply to [EMAIL_1].")
    summary = summarize(spy, PII_TICKET)
    assert scan_text(spy.sent_text()) == []
    assert summary.text == "The customer wants the refund for ord_100055; reply to davidwilliams@example.com."
    assert summary.redacted == "The customer wants the refund for [ORDER_1]; reply to [EMAIL_1]."


def test_streamed_summary_sends_only_redacted_text() -> None:
    spy = FakeClient(chunks=["Refund for [ORD", "ER_1] missing."])
    assert "".join(stream_summary(spy, PII_TICKET)) == "Refund for ord_100055 missing."
    assert scan_text(spy.sent_text()) == []


@pytest.mark.catches("email-in-logs")
def test_logs_hold_no_personal_data(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="ticket_ai")
    classify(FakeClient(tag_json()), PII_TICKET)
    summarize(FakeClient("Refund for [ORDER_1]."), PII_TICKET)
    assert "ticket=10038" in caplog.text  # the logs still say which ticket, so they stay useful
    assert scan_text(caplog.text, "log") == []
