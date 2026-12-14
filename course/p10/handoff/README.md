# Helios handoff package

Read in this order. `python -m handoff check` checks every link.

1. [Runbook](runbook.md): How to start, check, restart and roll back the four services we built for Helios support, and who to call when one misbehaves.
2. [Known limits](known-limits.md): What the four services cannot do, and what they do less well than the headline numbers suggest.
3. [Eval report](eval-report.md): How well each service does what it is for, measured on fixed test sets that run on every change.
4. [Extending the tests](extending-the-tests/README.md): How Helios's own team adds a test case and runs the harness, without us.
5. [Feedback loop](feedback-loop.md): How the services keep getting better after the forward deployed engineer leaves: agents flag bad output, someone reads the flags every week, and every confirmed failure becomes a test case that runs on every change.

The numbers behind the eval report, with the chart: [evidence.md](evidence.md).
