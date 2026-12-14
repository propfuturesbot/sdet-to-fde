"""Mask personal data before text reaches a log. The model sees the original (it runs inside the customer's
region); the shared log platform must not."""

from __future__ import annotations

import re

PATTERNS = (
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("POLICY", re.compile(r"\bPOL-\d{6}\b")),
    ("PHONE", re.compile(r"\+?\d[\d\s().-]{7,}\d")),
)


def redact(text: str) -> str:
    for label, pattern in PATTERNS:
        text = pattern.sub(f"[{label}]", text)
    return text
