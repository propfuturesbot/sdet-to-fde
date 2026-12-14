"""Read a ticket export into a Backlog: trusted tickets, rejected rows with reasons, and skipped empty rows.

The file is streamed row by row (csv.DictReader is an iterator), so memory holds one raw row at a time plus
the tickets we keep. Nothing crashes on a bad row: it is reported, so the person reading the summary knows
exactly what was left out and why.
"""

from __future__ import annotations

import csv
from pathlib import Path

from ticket_analyzer.models import Backlog, RejectedRow
from ticket_analyzer.normalise import COLUMNS, clean_row, find_problem, is_empty, to_ticket


def load_backlog(path: Path) -> Backlog:
    """Load the export at `path`. Raises FileNotFoundError, or ValueError if required columns are missing."""
    backlog = Backlog()
    # utf-8-sig drops the byte-order mark that spreadsheet tools put at the start of a CSV.
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        missing = [column for column in COLUMNS if column not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path} is missing columns: {', '.join(missing)}")
        for row in reader:
            line = reader.line_num
            if None in row:  # DictReader puts values beyond the header under the key None
                backlog.rejected.append(RejectedRow(line, "more values than columns"))
                continue
            cleaned = clean_row(row)
            if is_empty(cleaned):
                backlog.empty_rows += 1
                continue
            problem = find_problem(cleaned)
            if problem:
                backlog.rejected.append(RejectedRow(line, problem))
                continue
            backlog.tickets.append(to_ticket(cleaned))
    return backlog
