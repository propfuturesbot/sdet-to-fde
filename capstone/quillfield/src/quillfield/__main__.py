"""`python -m quillfield serve` runs the TMS API on 127.0.0.1:8100; `python -m quillfield export-inbox PATH`
writes the exceptions@ mailbox export."""

from __future__ import annotations

import sys
from pathlib import Path

from quillfield.api import serve
from quillfield.inbox import export_inbox


def main(argv: list[str]) -> int:
    match argv:
        case ["serve"]:
            serve()
        case ["export-inbox", path]:
            print(f"wrote {export_inbox(Path(path))} messages to {path}")
        case _:
            print(__doc__)
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
