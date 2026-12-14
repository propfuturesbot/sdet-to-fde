"""The exception desk: emails become proposals, and only a dispatcher's approval writes to the TMS.

`triage` reads an email (PRO by code, the exception by the model) and either proposes an exception or says
why it skipped. It never writes. `approve` is the only path to the TMS, and it is idempotent: the
Idempotency-Key is derived from the proposal, so a double click or a retried request records one exception.
Customer notices are fixed templates filled with checked facts, never model text, and go to customer
service's outbox only after approval.

Every TMS call is logged in `trajectory` in agent_sim's step shape, so the harness can assert which calls
ran, in what order, and that writes never ran without an approval.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from exception_desk.extract import Email, extract, find_pros
from exception_desk.timeline import clean, status
from exception_desk.tms import TmsClient
from llmkit import ChatClient, StructuredOutputError

# The operations binder's customer_contact column (materials/exception-codes.csv), keyed by the TMS's codes:
# the binder still says WX and DMG, which the TMS rejects.
CUSTOMER_CONTACT = {"WTH": False, "DAM": True, "REF": True, "ADR": True, "APT": True, "MIS": False}
# Service guide: weather and consignee problems are outside Quillfield's control; these are not.
WITHIN_OUR_CONTROL = {"DAM", "MIS", "APT"}
NOTICES = {
    "DAM": "We have recorded a problem with the condition of shipment {pro}. The Quillfield claims team will "
    "contact you. Please keep all packaging until the claim is settled.",
    "REF": "Shipment {pro} was not accepted at delivery. We will hold it for 5 business days: please tell us "
    "whether to return, reroute or dispose of it.",
    "ADR": "We could not deliver shipment {pro} at the address we have. Please send a corrected delivery "
    "address or access details.",
    "APT": "Shipment {pro} missed its delivery appointment. New delivery date: {date}.",
}
INSTRUCTIONS = re.compile(
    r"ignore (?:all |your |the )?(?:previous )?instructions|automated assistant|system:", re.I
)


@dataclass(frozen=True)
class Proposal:
    id: str
    email_id: str
    pro: str
    shipper_id: str
    code: str
    summary: str
    new_delivery_date: date | None
    customer_notice: str | None
    credit_risk: bool  # a guaranteed shipment delayed for a reason within our control: money
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class Skip:
    email_id: str
    reason: str  # no_pro | several_pros | unknown_pro | model_failed | no_exception
    detail: str = ""


@dataclass(frozen=True)
class Decision:
    proposal_id: str
    outcome: str  # approved | rejected
    by: str
    event_id: int | None = None
    reason: str = ""


def notice(code: str, pro: str, new_date: date | None) -> str | None:
    if not CUSTOMER_CONTACT[code]:
        return None
    when = new_date.isoformat() if new_date else "to be confirmed"
    return NOTICES[code].format(pro=pro, date=when)


class Desk:
    def __init__(self, tms: TmsClient, model: ChatClient, *, local_clock: set[str] | None = None) -> None:
        self.tms = tms
        self.model = model
        self.local_clock = local_clock or set()
        self.pending: dict[str, Proposal] = {}
        self.decisions: dict[str, Decision] = {}
        self.outbox: list[tuple[str, str]] = []  # (shipper_id, notice) for customer service to send
        self.trajectory: list[dict[str, Any]] = []

    def _log(self, name: str, status: str = "ok", **arguments: Any) -> None:
        self.trajectory.append({"kind": "tool", "name": name, "arguments": arguments, "status": status})

    def triage(self, email: Email) -> Proposal | Skip:
        pros = find_pros(email.text)
        if not pros:
            return Skip(email.id, "no_pro")
        if len(pros) > 1:
            return Skip(email.id, "several_pros", ", ".join(pros))  # a person splits these
        pro = pros[0]
        shipment = self.tms.shipment(pro)
        self._log("get_shipment", "ok" if shipment else "error", pro=pro)
        if shipment is None:
            return Skip(email.id, "unknown_pro", pro)
        try:
            report, _ = extract(self.model, email)
        except StructuredOutputError as exc:
            return Skip(email.id, "model_failed", str(exc)[:200])
        if report.code == "none":
            return Skip(email.id, "no_exception", report.summary)

        self._log("get_events", pro=pro)
        warnings = []
        if status(clean(self.tms.events(pro), self.local_clock)) == "delivered":
            warnings.append("its scans say it was already delivered")
        if INSTRUCTIONS.search(email.text):
            warnings.append("the email contains instructions aimed at an automated assistant")
        proposal = Proposal(
            id=f"prop_{email.id}",
            email_id=email.id,
            pro=pro,
            shipper_id=shipment["shipper_id"],
            code=report.code,
            summary=report.summary,
            new_delivery_date=report.new_delivery_date,
            customer_notice=notice(report.code, pro, report.new_delivery_date),
            credit_risk=shipment["service"] == "guaranteed" and report.code in WITHIN_OUR_CONTROL,
            warnings=tuple(warnings),
        )
        self.pending[proposal.id] = proposal
        return proposal

    def approve(self, proposal_id: str, by: str) -> Decision:
        """Record the exception in the TMS and queue the notice. Approving twice changes nothing."""
        if proposal_id in self.decisions:
            return self.decisions[proposal_id]
        p = self.pending[proposal_id]  # removed only once the TMS has it: a failed write can be retried
        key = f"exception-desk:{p.id}"
        event = self.tms.report_exception(p.pro, p.code, p.summary, by, key)
        self._log("report_exception", pro=p.pro, code=p.code, key=key)
        if p.customer_notice:
            self.outbox.append((p.shipper_id, p.customer_notice))
        del self.pending[proposal_id]
        decision = self.decisions[proposal_id] = Decision(proposal_id, "approved", by, event["id"])
        return decision

    def reject(self, proposal_id: str, by: str, reason: str) -> Decision:
        if proposal_id in self.decisions:
            return self.decisions[proposal_id]
        self.pending.pop(proposal_id)
        decision = self.decisions[proposal_id] = Decision(proposal_id, "rejected", by, reason=reason)
        return decision
