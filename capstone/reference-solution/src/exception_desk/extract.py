"""Read one exceptions@ email into a structured exception: the model's one narrow job.

What a regular expression or a lookup can do, code does: PRO numbers are found and normalised here
(`find_pros`), checked against the TMS by the desk, and personal data is masked before any text reaches the
model. The model only judges what happened (the code), the new delivery date and a one-line summary, and
its answer must fit `ExceptionReport` or it is rejected.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from importlib import resources
from typing import Literal

from eval_runner.pii_scanner import PATTERNS
from pydantic import BaseModel, ConfigDict, Field

from llmkit import ChatClient, ChatResult, Message, complete_json

Code = Literal["WTH", "DAM", "REF", "ADR", "APT", "MIS", "none"]

# QF4100217, QF 4100217, QF-4100217, 4100217, and the letter O typed for a zero (QF41OO217).
PRO = re.compile(r"(?<![\w-])(?:QF[\s-]?)?([0-9O]{7})(?![\w])", re.IGNORECASE)
REDACT = ("EMAIL", "PHONE", "CARD")


class ExceptionReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Code
    new_delivery_date: date | None = None
    summary: str = Field(max_length=300)


@dataclass(frozen=True)
class Email:
    id: str
    received_at: str
    sender: str
    subject: str
    body: str

    @property
    def text(self) -> str:
        return f"{self.subject}\n{self.body}"


def find_pros(text: str) -> list[str]:
    """Every PRO number in the text, normalised to QF + 7 digits, in order of first mention, no repeats.
    A 7-character run needs at least one real digit, so a word like OOOOOOO is not a PRO."""
    found: dict[str, None] = {}  # a dict keeps insertion order: an ordered set
    for match in PRO.finditer(text):
        digits = match.group(1).upper().replace("O", "0")
        if any(c.isdigit() for c in match.group(1)):
            found[f"QF{digits}"] = None
    return list(found)


def redact(text: str) -> str:
    """Mask emails, phone numbers and card numbers with numbered placeholders ([PHONE_1])."""
    counters: dict[str, int] = {}
    for kind in REDACT:

        def placeholder(_: re.Match[str], kind: str = kind) -> str:
            counters[kind] = counters.get(kind, 0) + 1
            return f"[{kind}_{counters[kind]}]"

        text = PATTERNS[kind].sub(placeholder, text)
    return text


def load_prompt(version: str = "v1") -> str:
    return resources.files("exception_desk.prompts").joinpath(f"extract.{version}.md").read_text()


def extract_messages(email: Email, version: str = "v1") -> list[Message]:
    """Rules in the system message; the email, masked and fenced, in the user message. The fence cannot be
    closed from inside the email."""
    body = redact(email.body).replace("</email>", "<\\/email>")
    content = f"Received: {email.received_at}\nSubject: {redact(email.subject)}\n\n<email>\n{body}\n</email>"
    return [{"role": "system", "content": load_prompt(version)}, {"role": "user", "content": content}]


def extract(client: ChatClient, email: Email, version: str = "v1") -> tuple[ExceptionReport, ChatResult]:
    """Raises llmkit.StructuredOutputError when the model cannot produce a valid report."""
    return complete_json(client, extract_messages(email, version), ExceptionReport)
