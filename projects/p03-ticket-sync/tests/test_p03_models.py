"""The Ticket model: accepts the Helios shape, refuses anything else loudly."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from mock_helpdesk import make_tickets
from ticket_sync.models import SchemaDriftError, parse_ticket

HELIOS_TICKET = make_tickets(1)[0]


def test_p03_parses_a_helios_ticket() -> None:
    ticket = parse_ticket(HELIOS_TICKET)
    assert ticket.id == 10001
    assert ticket.updated_at == datetime(2026, 11, 1, tzinfo=UTC)
    assert ticket.to_api() == HELIOS_TICKET


def test_p03_schema_drift_fails_loudly() -> None:
    drifted = {k: v for k, v in HELIOS_TICKET.items() if k != "requester_email"}
    drifted["requester"] = {"email": HELIOS_TICKET["requester_email"]}
    with pytest.raises(SchemaDriftError) as caught:
        parse_ticket(drifted)
    message = str(caught.value)
    assert "ticket 10001" in message
    assert "requester_email: Field required" in message
    assert "requester: Extra inputs are not permitted" in message


@pytest.mark.parametrize(
    ("field", "value"),
    [("status", "archived"), ("updated_at", "yesterday"), ("updated_at", "2026-11-01T00:00:00")],
)
def test_p03_bad_values_are_drift_too(field: str, value: str) -> None:
    with pytest.raises(SchemaDriftError, match=field):
        parse_ticket({**HELIOS_TICKET, field: value})
