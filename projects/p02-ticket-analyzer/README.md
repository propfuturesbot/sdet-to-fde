# Project 2: the ticket analyzer

Helios asks: **"Tell us what is in our ticket backlog."** You answer with a command-line tool that reads their
ticket export (a CSV file) and prints a summary a manager can read in two minutes: how many tickets, how many
are waiting on the team, which are the oldest, which accounts write in most, and which rows of the export
could not be trusted.

You build it in plain Python, standard library only (`csv`, `json`, `argparse`, `pathlib`, `datetime`,
`collections`, `heapq`, `dataclasses`), and test it with pytest.

## What is here

| Path | What it is |
|---|---|
| `data/backlog.csv` | the Helios export: 2,500 seeded tickets plus the problems real exports have |
| `data/backlog-small.csv` | 21 lines with every planted problem, for lessons and tests |
| `scripts/make_backlog.py` | how `backlog.csv` was made from the seeded Helios database |
| `starter/src/ticket_analyzer/` | where you start: it runs, but its numbers are wrong |
| `solution/src/ticket_analyzer/` | the finished analyzer |
| `tests/` | the tests, from your first assert to golden numbers and CLI tests |
| `ci-example/ci.yml` | a GitHub Actions workflow to copy into your own repository |

The package has one module per step, and each step is a set of plain functions:

```
load.py       read the CSV row by row, skip empty rows, reject broken rows with a reason
normalise.py  clean one row ("Open " -> "open") and decide whether it can be trusted
summarise.py  count by status, priority, channel, language; the backlog; the oldest open tickets
report.py     Markdown for people, JSON for programs
cli.py        the command line (argparse)
models.py     the Ticket, RejectedRow and Backlog dataclasses
```

## Run it

From the repository root:

```bash
PYTHONPATH=projects/p02-ticket-analyzer/solution/src \
  uv run python -m ticket_analyzer projects/p02-ticket-analyzer/data/backlog.csv

# JSON, with ages measured on a day you choose
PYTHONPATH=projects/p02-ticket-analyzer/solution/src \
  uv run python -m ticket_analyzer projects/p02-ticket-analyzer/data/backlog.csv --format json --as-of 2026-12-01

# --help explains every option
PYTHONPATH=projects/p02-ticket-analyzer/solution/src uv run python -m ticket_analyzer --help
```

Use `starter/src` instead of `solution/src` to run your own version. Without `--as-of`, ages are measured on
the day of the newest ticket in the file, so the summary is the same whenever you run it.

To rebuild the CSV (it is committed, so you rarely need to): `uv run helios seed`, then
`uv run python projects/p02-ticket-analyzer/scripts/make_backlog.py`.

## Test it

```bash
uv run pytest -q projects/p02-ticket-analyzer                  # the solution: everything passes
uv run pytest -q projects/p02-ticket-analyzer --tree starter   # your starter: the bug-catching tests xfail
```

Tests marked `@pytest.mark.catches("...")` exist to catch a planted bug. On the starter they are expected to
fail (pytest shows them as `x`); when you fix a bug, its tests start passing and pytest reports them as
`XPASS(strict)` failures, which is your signal to run them against your fixed code without `--tree starter`.

| File | What it teaches |
|---|---|
| `test_p02_normalise.py` | plain asserts, parametrized cases |
| `test_p02_load.py` | temporary files (`tmp_path`), fixtures, `pytest.raises`, the empty-row and malformed-row bugs |
| `test_p02_summarise.py` | testing pure functions with hand-made tickets |
| `test_p02_golden.py` | golden numbers: the exact summary of `backlog-small.csv`, counted by hand |
| `test_p02_report.py` | checking text output |
| `test_p02_cli.py` | calling `main(argv)` and reading the output with `capsys` |

## Concepts in this project

**Streaming a file.** `for row in reader:` in `load.py` reads one row at a time: `csv.DictReader` is an
iterator, so memory holds one raw row at a time (plus the tickets you keep) instead of the whole file as text.
The same loop works on a 2,500-row export and on a 25-million-row one.

**Counting with a hash map.** `Counter(getattr(ticket, column) for ticket in tickets)` in `summarise.py`
counts every value in one pass. A `Counter` is a dictionary, and looking a key up in a dictionary takes the
same time however big it is, so counting n tickets is O(n). Taking each status and looping over all tickets
to count it (nested loops) is O(statuses x n) and grows into O(n^2) when the values are many, as account ids
are.

**Top k without sorting everything.** `heapq.nsmallest(limit, open_tickets, key=...)` finds the ten oldest
open tickets while keeping only ten in a small heap: O(n log k) with k = 10. Sorting every open ticket and
taking the first ten is O(n log n) and does work you then throw away. For a few hundred tickets both are
instant; the habit matters when n is millions.

**Stable, readable ordering.** `sorted(counts.items(), key=lambda item: (-item[1], item[0]))` sorts largest
count first and breaks ties by name. Without the tie-break, two accounts with the same count could swap
places between runs, and a golden-number test would fail for no real reason. O(m log m) for m distinct values.

**Dataclasses for records.** `class Ticket` in `models.py` is a frozen dataclass: named, typed fields instead
of a dict with string keys, so `ticket.stauts` is an error at once (and in mypy) rather than a silent `None`.
`frozen=True` means no step can change a ticket behind another step's back.

**Single responsibility.** Each module does one job: `load` reads, `normalise` cleans, `summarise` computes,
`report` formats, `cli` talks to the terminal. `summarise(backlog)` returns plain data and prints nothing, so
the test checks the same numbers the Markdown and the JSON show, and a new output format (say, HTML) only
touches `report.py`.

**Reject, never guess.** `find_problem(row)` returns a reason (`"missing status"`) instead of letting a broken
row through or crashing. The summary lists every rejected row with its line number, so the customer can fix
the source data, and every count is a count of tickets you trust. This is the rule of the lesson "What
correct count means when rows are broken", written down as `test_p02_golden.py`.

**Errors for people, not tracebacks.** `main(argv) -> int` checks the file exists and turns `ValueError` into
`error: ...` on stderr with exit code 2; `parse_as_of` raises `argparse.ArgumentTypeError`, so a bad date is a
usage message. Returning the exit code instead of calling `sys.exit` makes `main` testable like any function.

**Deterministic output.** The default `--as-of` is the newest `created_at` in the file, not today, so the same
file always gives the same summary. A report that changes every day cannot have golden tests.
