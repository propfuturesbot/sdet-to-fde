"""Then the tool: the same redaction with Microsoft Presidio (MIT), for comparison with redact.py.

Presidio finds personal data with regexes *and* a named-entity model (spaCy), so it also catches person names,
addresses and other countries' phone formats that our four regexes miss; the price is a large dependency, a
language model to download and slower, less predictable results. It is optional here:

    uv pip install presidio-analyzer presidio-anonymizer && uv run python -m spacy download en_core_web_lg

Like redact.py it produces typed placeholders and returns the mapping, which stays in this process.
"""

from __future__ import annotations

try:
    from presidio_analyzer import AnalyzerEngine
except ImportError:  # optional: the course runs without it
    AnalyzerEngine = None

# Presidio's entity names -> our placeholder types.
ENTITIES = {"EMAIL_ADDRESS": "EMAIL", "PHONE_NUMBER": "PHONE", "CREDIT_CARD": "CARD", "PERSON": "NAME"}


def presidio_redact(text: str, language: str = "en") -> tuple[str, dict[str, str]]:
    """Return the redacted text and the placeholder -> value mapping."""
    if AnalyzerEngine is None:
        raise RuntimeError("presidio-analyzer is not installed (see this module's docstring)")
    findings = AnalyzerEngine().analyze(text=text, entities=list(ENTITIES), language=language)
    mapping: dict[str, str] = {}
    by_value: dict[str, str] = {}
    counts: dict[str, int] = {}
    pieces: list[str] = []
    end = 0
    for f in sorted(findings, key=lambda f: f.start):
        if f.start < end:  # overlapping findings: the first one already covers this span
            continue
        value, kind = text[f.start : f.end], ENTITIES[f.entity_type]
        if value not in by_value:
            counts[kind] = counts.get(kind, 0) + 1
            by_value[value] = f"[{kind}_{counts[kind]}]"
            mapping[by_value[value]] = value
        pieces += [text[end : f.start], by_value[value]]
        end = f.end
    return "".join([*pieces, text[end:]]), mapping
