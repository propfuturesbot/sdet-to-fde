"""The exception desk: Quillfield's exceptions@ emails become exception proposals that a dispatcher approves
before anything is written to the TMS or sent to a customer (the capstone's reference solution)."""

from exception_desk.desk import Decision, Desk, Proposal, Skip
from exception_desk.extract import Email, ExceptionReport, extract, find_pros, redact
from exception_desk.tms import IncompleteSync, TmsClient, TmsError

__all__ = [
    "Decision",
    "Desk",
    "Email",
    "ExceptionReport",
    "IncompleteSync",
    "Proposal",
    "Skip",
    "TmsClient",
    "TmsError",
    "extract",
    "find_pros",
    "redact",
]
