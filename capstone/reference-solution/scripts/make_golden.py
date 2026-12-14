"""Write data/golden.jsonl: every inbox message that reaches the model (one PRO, known to the TMS), labelled.

The labels come from the seed's record of what each message reports (quillfield.inbox.build_inbox). In a
real engagement this is the step where you and a dispatcher label a sample by hand; here the seed lets the
course ship labels that are right by construction. Run from the repository root:

    uv run python capstone/reference-solution/scripts/make_golden.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

CAPSTONE = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(CAPSTONE / "quillfield" / "src"), str(CAPSTONE / "reference-solution" / "src")]

from quillfield.inbox import build_inbox, email_json  # noqa: E402

FIELDS = ("id", "received_at", "subject", "body")
UNREACHABLE = {"two_shipments", "unknown_pro"}  # stopped by code before any model call


def main() -> None:
    emails, truths = build_inbox()
    lines = []
    for email, truth in zip(emails, truths, strict=True):
        if truth.pro is None or truth.trap in UNREACHABLE:
            continue
        row = email_json(email)
        tags = [truth.code] + ([truth.trap] if truth.trap else [])
        lines.append(
            {
                "id": email.id,
                "input": {k: row[k] for k in FIELDS} | {"sender": row["from"]},
                "expected": json.dumps({"code": truth.code, "date": truth.eta}),
                "tags": tags,
            }
        )
    out = CAPSTONE / "reference-solution" / "data" / "golden.jsonl"
    out.write_text("".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), encoding="utf-8")
    print(f"wrote {len(lines)} cases to {out}")


if __name__ == "__main__":
    main()
