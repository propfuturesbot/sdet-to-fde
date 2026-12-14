# Weekly quality report: Helios ticket assistant, simulated week of 7 days

## Headline

- Eval score 96.5% on 57 golden cases (baseline 96.5%).
- Thumbs down on 18.8% of 96 ratings. Agents rewrote 56 of 420 drafts sent (over half the words changed); mean edit 12.2%.
- Spend $13.15; routing saved $0.77, the cache $3.27.
- Alerts fired: 1. New golden-set cases from production: 2.

## Traffic, latency and cost by feature

| Feature | Requests | Errors | p50 | p95 | Cost |
|---|---:|---:|---:|---:|---:|
| tag | 399 | 0 (0.0%) | 24.4 s | 59.9 s | $5.22 |
| draft | 420 | 0 (0.0%) | 45.6 s | 76.0 s | $7.93 |

## Routing and caching

- Tagging: 126 of 399 tickets answered by the small model; 273 (68.4%) escalated to the strong one.
- Draft cache: 124 hits of 420 lookups (29.5%), $3.27 of model calls not made.

## Spend by customer (top)

| Customer | Spend |
|---|---:|
| acc_0001 | $1.12 |
| acc_0021 | $1.10 |
| acc_0033 | $0.98 |
| acc_0009 | $0.96 |
| acc_0028 | $0.94 |

## Alerts

- slow-drafts: firing at 7 checks, first on day 1 at 09:50

## Notes

- Traffic and agent feedback are simulated (seeded); model answers, tokens and latencies are project 5's recordings; prices are placeholder hosted rates. See helios_ops/week.py.
- 47 distinct rejected drafts (thumbs down or rewritten) are queued for review as draft golden cases; corrected tags go into the golden set directly.
- Draft latency is the recorded qwen3:4b summaries' (43-76 s, thinking on, shared GPU): far over an interactive budget. Cached drafts answer at once and are not in the latency columns.
