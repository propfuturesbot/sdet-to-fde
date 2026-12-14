# Project 10: instructor notes (delivery and handoff)

Part 10 is mostly writing, and the writing is graded on evidence: every number traces to a results file or a
test, every link resolves, every limit is stated before someone else finds it. The tool in
`projects/p10-handoff/` exists to make those three things checkable. The starter is the solution with two
planted bugs; `diff -r solution/src starter/src` shows only the lines below.

## The planted bugs

| Bug (marker) | Where | What the starter does | The fix |
|---|---|---|---|
| `unanswered-cases-dropped` | `evidence.py`, `outcome` | filters out cases whose every run raised ("no answer: nothing to score") before counting. The headline describes a smaller test than the one that ran: the first prompt shows "46 of 53 right (86.8%)" instead of "46 of 57 (80.7%)", and the chart has no "No answer" segment at all | count over `run.cases`, every case; an unanswered case is a miss in its own bucket |
| `nested-broken-link` | `package.py`, `_key` | keys the visited set by file name. `extending-the-tests/README.md` looks already visited because the index is `README.md`, so it is never read: its broken links pass, and its required headings are checked but its links are not | key by the resolved path: the file's identity, not its name |

Both bugs pass every "happy" test. The starter draws a chart, writes a sentence, builds the Helios package
and says "0 problem(s)". That is the lesson: the dangerous bugs in reporting code produce confident output.

## Which tests catch which bug

| Bug | Tests (all in `projects/p10-handoff/tests/`) | Lesson |
|---|---|---|
| `unanswered-cases-dropped` | `test_p10_evidence.py`: `unanswered_tickets_count_against_the_headline` (the real first-prompt run, 4 timeouts), `a_case_that_raised_is_a_failure_not_a_smaller_test`; `test_p10_chart.py`: `the_chart_shows_unanswered_tickets` | 10.4 |
| `nested-broken-link` | `test_p10_package.py`: `a_broken_link_in_a_nested_readme_is_reported`, `every_file_with_the_same_name_is_visited`, `the_package_is_read_breadth_first_from_the_index`; `test_p10_helios.py`: `every_page_of_the_helios_package_is_read` | 10.9-10.12, 10.16 |

Results: solution 65 passed; starter 58 passed, 7 xfailed. Under a second each, no network, no model.

## Showing the bugs on real data

The first bug lives in a real run. Project 5's first prompt made the 4B model argue with itself until four
calls timed out, so `data/runs/first-prompt-strong.json` has four cases whose output is
`error: CassetteMiss` (no answer was ever recorded). The eval runner's own summary says 0.807; the starter's
chart says 86.8%. Ask the class which number they would put in front of the sponsor, and why the eval runner
and the chart disagree.

```bash
R=projects/p10-handoff/data/runs
for t in solution starter; do PYTHONPATH=projects/p10-handoff/$t/src uv run python -m handoff chart \
  chart.svg --run "First prompt=$R/first-prompt-strong.json" --focus "First prompt"; done
```

For the second, break a link in the nested page of the real package and run the check with both trees:
change `../feedback-loop.md` to `../feedback-loops.md` in `course/p10/handoff/extending-the-tests/README.md`.
The solution reports `extending-the-tests/README.md:42: broken link: ../feedback-loops.md` and "7 files
read"; the starter reports "6 files read, 0 problem(s)". The file count is the clue. Undo the edit after.

## Lessons and where they live

| Lessons | Deliverable | Code |
|---|---|---|
| 10.1-10.3 demo structure, script, what to leave out | [demo-script.md](demo-script.md) | - |
| 10.4 test evidence for people who do not read code | [handoff/evidence.md](handoff/evidence.md), [handoff/evidence.svg](handoff/evidence.svg) | `evidence.py`, `chart.py` |
| 10.5 status updates | [status-update.md](status-update.md) from [status-items.yaml](status-items.yaml) | `status.py` |
| 10.6-10.7 pushback, scope creep | [pushback-and-scope-creep.md](pushback-and-scope-creep.md) | - |
| 10.8 "we should not build this" | [should-not-build.md](should-not-build.md) | - |
| 10.9-10.12 runbook, limits and eval report, extending the tests, feedback loop | [handoff/](handoff/README.md) | `package.py` (`build`, `check`) |
| 10.13 field lessons to the product team | [field-report.md](field-report.md) | `field_report.py` |
| 10.14 the recorded demo | [demo-script.md](demo-script.md) (record it; five minutes, hard stop) | - |
| 10.15 the executive brief | [executive-brief.md](executive-brief.md) | - |
| 10.16 the handoff package | [handoff/README.md](handoff/README.md), checked by `build_helios.sh` | `package.py` |

## Where the numbers come from

Every number in these documents is in a committed artefact:

- Tagging: `projects/p10-handoff/data/runs/*.json`, replayed from project 5's cassettes by
  `scripts/make_runs.sh`; agrees with [the accuracy report](../p05/accuracy-report.md) (93.0%, 98.2%, 96.5%),
  held by `test_p10_the_three_setups_match_the_accuracy_report`. Latency figures (2.6 s, 12.4 s) are the
  accuracy report's live run, not the replay.
- Assistant: [go / no-go](../p06/go-no-go.md) (36 of 36, 6 of 7, kappa 0.40, q41 "Dublin").
- Refund agent: [risk register](../p07/risk-register.md) and project 7's instructor notes (30 injections,
  1 refund requested and refused on the solution).
- Field report: the per-language figures (de 2 of 5, pt 1 of 4, 9 of 22 non-English missed) are computed from
  `first-prompt-strong.json` with `RunResult.by_tag`.

Decisions in the deliverables that Helios has not made (the 90-day retention, the reason field on
rejections, a tag-correction export) are marked as proposed or not built.

## Marking the student's version

- The chart: one accent colour on the recommended setup only; the title is a sentence with counts ("55 of 57"),
  not only a percentage; the denominator is the whole golden set.
- The status update: every "done" has a number or a test; every "at risk" has a plan; every request names who
  and by when. `python -m handoff status` refuses anything else.
- The package: `python -m handoff check` exits 0 with `--root` at the repository, and the student can explain
  why the walk is breadth-first from the index (reading order, and each file read once).
- The writing: no exclamation marks, no hype words (`test_p10_deliverables_are_plain`), and each limit in
  known-limits names its evidence.

## Discussion prompts

- The eval runner's summary already said 0.807. Why did a second tool that recomputes from the cases disagree,
  and which one should a report quote? (One source of truth; when two disagree, the test decides.)
- The starter's check said "0 problem(s)". What in its output would have told you it read one file fewer?
- The demo leaves out the 22,000-token argument and the judge's kappa. Both are true and interesting. Who
  should hear them, and in which document?
- "We should not build this" recommends a faster approval screen instead. What evidence would change the
  recommendation, and who has to agree to it?
