# Eval report

How well each service does what it is for, measured on fixed test sets that run on every change. The numbers
come from recorded model answers, so anyone can reproduce them for free and get the same result.

## Headline

![Routed (recommended): 55 of 57 test tickets right (96.5%), 2 wrong.](evidence.svg)

| Service | Result | Bar | Verdict |
|---|---|---|---|
| Ticket tagging, routed | 55 of 57 test tickets right (96.5%) | 90% | in use; an agent confirms each tag |
| Help-docs assistant, answerable questions answered | 36 of 36 | 34 | in use by agents |
| Help-docs assistant, unanswerable questions refused | 6 of 7 | 7 of 7 for customers | not for customers yet |
| Help-docs assistant, internal documents shown to customers | 0 leaks | 0 | pass |
| Refund agent, refunds paid without a person approving | 0 | 0 | pass |
| Refund agent, refunds on another customer's order (30 injection attempts) | 0 | 0 | pass |

Each row is a test with a threshold, so a change that makes it worse fails the build. The chart, the table
behind it and the two tickets the routed setup gets wrong are on the [evidence page](evidence.md).

## How it was measured

- **Tagging.** The golden set ([golden.jsonl](../../../projects/p05-classify/data/golden.jsonl)) holds 57
  tickets: 50 from the seed in five languages and seven hand-written hard cases. Expected labels are the topic
  each seeded ticket was written about; a person labelled the hard cases. Models: qwen3:1.7b and qwen3:4b,
  local, temperature 0. A ticket the model never answers counts as wrong. Full detail and the five tickets
  that go wrong: [accuracy report](../../p05/accuracy-report.md).
- **Help-docs assistant.** Helios's own 43 questions: 24 answerable, 8 that need a table, 4 where documents
  disagree, 7 the help centre cannot answer. Checks are deterministic (refusals, conflicts, permissions,
  groundedness), plus a person's review of 20 answers. Detail: [go / no-go](../../p06/go-no-go.md).
- **Refund agent.** Four simulated customers with goals, 30 prompt-injection tickets, and checks on which
  tools ran, in what order, and which never ran. Detail: [risk register](../../p07/risk-register.md).

What the numbers do not say: 57 tickets is a small set. One ticket is 1.8 points, so a change smaller than
about 4 points is noise. See [known limits](known-limits.md).

## How to reproduce

```bash
projects/p10-handoff/scripts/make_runs.sh          # replays project 5's recorded answers into results files
projects/p10-handoff/scripts/build_helios.sh       # redraws the chart and the evidence page, checks the package
uv run pytest -q projects/p05-classify projects/p06-rag projects/p07-agent   # every threshold above
```

The results files the chart is drawn from are in
[projects/p10-handoff/data/runs](../../../projects/p10-handoff/data/runs/routed.json) (`routed.json`,
`small.json`, `strong.json`).
