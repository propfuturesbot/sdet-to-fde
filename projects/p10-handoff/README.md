# Project 10: hand it over

Helios asks: **"What do we get when you leave, and how do we know it still works?"** You turn what you
built in projects 3 to 7 into evidence people outside engineering can use: one chart and one sentence from
the eval results, a weekly status update, and a handoff package (runbook, known limits, eval report,
extending the tests, feedback loop) that a tool checks for completeness before anyone reads it.

Part 10 is mostly writing. The writing is in `course/p10/`; this project is the small tool that keeps the
writing honest: every number in it comes from a results file, and every link in it resolves.

## What is here

| Path | What it is |
|---|---|
| `starter/src/handoff/` | where you start: it runs, but two planted bugs inflate the headline and miss a broken link |
| `solution/src/handoff/` | the finished tool |
| `tests/` | evidence, chart, status, Markdown, package check, field report, CLI, and the real Helios deliverables |
| `data/runs/*.json` | project 5's eval results (eval runner format), replayed from its recorded model answers |
| `scripts/make_runs.sh` | writes `data/runs/` again (free, offline, about a minute) |
| `scripts/build_helios.sh` | redraws the Helios chart and evidence page, rebuilds the index, checks the package |
| `../../course/p10/` | the deliverables: demo script, executive brief, handoff package, status update, field report |

One module per job:

```
evidence.py      results file -> Outcome (right / wrong / no answer) -> the one sentence
chart.py         Outcome list -> the evidence chart (SVG or PNG), Graphite look
status.py        work items (YAML) -> checked -> "Done / At risk / What we need" in Markdown
markdown.py      headings, links (outside code), GitHub anchors, an index's one-line summary
package.py       build a package's generated parts; check it: breadth-first walk over its links
field_report.py  the field report template, and the check that a filled one is ready to send
cli.py           python -m handoff chart | status | build | check | field-report
```

## Run it

From the repository root:

```bash
export PYTHONPATH=projects/p10-handoff/solution/src      # starter/src for your own version
R=projects/p10-handoff/data/runs

uv run python -m handoff chart chart.svg --run "Small=$R/small.json" --run "Routed=$R/routed.json" \
  --focus Routed                                          # prints the sentence, writes the chart
uv run python -m handoff status course/p10/status-items.yaml   # the weekly update, from its items
uv run python -m handoff check course/p10/handoff         # is the Helios package complete? exit 1 if not
uv run python -m handoff field-report new --out my-report.md   # the template
uv run python -m handoff field-report check course/p10/field-report.md

projects/p10-handoff/scripts/build_helios.sh              # rebuild the generated parts of the package
```

`--run LABEL=FILE` takes any results file the eval runner writes (`python -m eval_runner run ... --out`), so
the same chart works for your own projects.

## Test it

```bash
uv run pytest -q projects/p10-handoff                  # the solution: all pass
uv run pytest -q projects/p10-handoff --tree starter    # the starter: the bug-catching tests xfail
```

Under a second, offline. `test_p10_helios.py` holds the real deliverables in place: the Helios package must
pass the check, the committed evidence page and index must match what the tool generates from
`data/runs/`, the status update must match its YAML, and no deliverable may use an exclamation mark or a hype
word.

## Concepts in this project

**One source of truth for every number.** `outcome()` in `evidence.py` turns a run into an `Outcome` once;
the chart (`draw`), the sentence (`sentence`), the evidence table (`evidence_markdown`) and the tests all read
that one object, so the chart cannot say 96.5% while the text says 97%. The committed files are checked
against a fresh build (`test_p10_the_committed_evidence_matches_the_results_files`), the same idea as a
golden file.

**The denominator is the whole test.** `outcome()` computes `misses` over `run.cases`, all of them, and a
case whose every run raised (`unanswered`) is a miss. Filtering it out first would turn "46 of 57" into
"46 of 53" and report a smaller, easier test than the one that ran. O(n) over the cases.

**Classify, then group: a dict of lists.** `render()` in `status.py` groups items by state into
`groups: dict[State, list[Item]]` in one pass (O(n)), sorts only the requests by date (O(k log k) for k
requests), and always prints all three sections, so an empty one says so instead of disappearing.

**Validate at the boundary, report everything at once.** `parse()` turns untrusted YAML into frozen
`Item` dataclasses and collects every problem into a `StatusError` instead of stopping at the first one. The
rules (`REQUIRED`) are data, a dict from state to the fields it needs, not a chain of `if`s.

**The completeness check is graph reachability.** `check()` in `package.py` treats Markdown files as nodes
and relative links as edges, and runs a breadth-first search from the index with a `deque` and a `seen`
set: each file is read once and each link checked once, O(V + E), and a cycle of links cannot loop it. The
same walk finds broken links (an edge to nothing), missing sections (a required node absent or unreached) and
orphans (`rglob("*.md")` minus `seen`: nodes no path reaches).

**A set is only as good as its key.** `_key()` decides when two links point at the same file. The resolved
path is the file's identity; its name is not. Keyed by name, `extending-the-tests/README.md` looks already
visited because the index is also `README.md`, and nothing it links to is ever checked: the second seeded
bug.

**Parse what you check, and skip what is not prose.** `prose_lines()` in `markdown.py` drops fenced code and
inline code before anything looks for links or headings, so a command in a runbook is never mistaken for a
link. Anchors are checked with `slug()`, the rule GitHub uses to turn a heading into `#an-anchor`.

**Deterministic artefacts.** The chart is written with `svg.hashsalt` fixed and no date or creator in its
metadata, and the text stays text (`svg.fonttype: none`), so the committed SVG changes only when the
numbers do and its diff is readable. Status, index and evidence pages contain no timestamps for the same
reason.

**Exit codes are the interface.** `check`, `status` and `field-report check` exit 1 when they find a
problem, so the same commands gate a pull request in CI.
