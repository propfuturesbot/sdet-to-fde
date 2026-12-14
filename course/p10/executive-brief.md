# Helios support automation: executive brief

To: Helios head of support. From: the forward deployed engineer. Week ending 18 December 2026. One page.

## In one sentence

Ticket tagging and the help-docs assistant are ready for your agents now, the refund agent is ready for a
pilot with a person approving every refund, and nothing is ready to answer customers on its own yet.

## What you have

| What | What it does for your team | How well, measured | Status |
|---|---|---|---|
| Ticket tagging | puts one of eight topics on every ticket | 55 of 57 test tickets right (96.5%), in about 2.6 s, or 15 s when it double-checks | in use; agents confirm |
| Help-docs assistant | drafts answers from the help centre, with sources | 36 of 36 answerable questions answered; refuses 6 of 7 it should refuse | agents only |
| Refund agent | finds the order, checks the policy, proposes a refund | 0 refunds without approval; 0 on someone else's order in 30 attack attempts | pilot |
| Ticket sync and reconciliation | keeps our copy of tickets current; matches tickets to billing | every difference between the systems explained | in use |

The models run on your own server: no ticket leaves your network, and there is no per-ticket fee.

## What it cannot do yet

- **Answer customers directly.** The assistant gave one confident wrong answer (the city of your EU data
  region) to a question it should have refused. The bar for customers is 7 of 7 refusals and no answer that a
  reviewer scores 1 out of 5. We expect to meet it within two weeks and will show you the re-measured
  numbers before anything changes.
- **Pay refunds by itself.** By design. A person approves each one, and approving twice pays once.
- **Notice a stale help article.** It follows the newest document on a topic, but an old article with
  nothing newer to contradict it is still served. Retiring stale articles at the source is the fix.

## What it costs to keep

About one hour a week of your support lead's time: read the thumbs-down answers and rejected refunds, and
turn each confirmed failure into a test case. The handoff package explains how, step by step, and every
quality number above is re-checked automatically on every change.

## What we need from you

1. **An owner for the help centre's freshness**, by Tuesday 22 December.
2. **Your support lead's ruling on five test tickets** whose right topic is arguable, by Thursday
   17 December. Until then the tagging score could move by up to 9 points either way.
3. **Agreement that customer-facing answers wait for the bar above**, at the next weekly review.

The evidence behind every number is in the [handoff package](handoff/README.md).
