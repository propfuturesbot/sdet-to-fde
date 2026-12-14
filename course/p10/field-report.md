# Field report: Helios, eval totals that hide failures

From: the forward deployed engineer on Helios. To: the eval runner's product team. December 2026.

## What we saw

Twice at Helios a single accuracy number looked fine while a whole group of cases failed. The first tagging
prompt scored 80.7%, which reads as "needs tuning". Broken down by language, German was at 40% and
Portuguese at 25%: the prompt sent every non-English ticket to a label that does not exist.

## Who it affects

Every customer who reads the summary line first, which is every customer. Helios's support lead asked for
"the one number" in the first week. Any team with tickets in more than one language, or with a few rare
topics, has groups small enough to vanish in a total.

## Evidence

- Project 5 first prompt, large model: 80.7% overall, 40% on German (2 of 5) and 25% on Portuguese (1 of 4),
  five answers with an invented label ([accuracy report](../p05/accuracy-report.md), "The bug this report caught").
- The same run had four tickets with no answer at all (the model timed out). Our own first evidence chart
  left them out and showed 86.8% instead of 80.7%, until a test caught it
  (`test_p10_unanswered_tickets_count_against_the_headline`).
- The per-tag breakdown exists (`RunResult.by_tag`, printed as a table under a run), but the results file's
  `summary` carries only totals, and the summary is what gets pasted into reports.

## What we did in the field

We printed the breakdown by language and topic under every run, and counted unanswered cases as failures in
the chart we show to Helios. That is a few lines in each project, and the next customer gets none of it.

## What we ask the product team

Make the summary show its worst group. Concretely: the run summary, printed and saved, names the
lowest-scoring tag with its count next to the total, and reports unanswered cases as their own number,
always in the denominator. Done means a run like the first prompt shows "80.7% overall; lowest: pt 25%
(1 of 4); 4 unanswered" without any option set.

## What happens if nothing changes

The next customer with a multilingual help desk ships a prompt that fails a language, and the first person to
notice is a customer in that language. At Helios that would have been 9 of 22 non-English test tickets (41%)
tagged wrong or not at all.
