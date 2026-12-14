# Accuracy report: ticket tagging (classify.v1)

**For:** Helios Support's support lead
**Measured on:** the golden set, `projects/p05-classify/data/golden.jsonl`: 50 seeded tickets (32 English, 6
Spanish, 4 each German, French, Portuguese; every one of the eight topics) plus 7 hand-written hard cases
(mixed signals, an Italian ticket, topics the seed never writes in other languages). Expected labels are the
topic each seeded ticket was generated from; the hard cases were labelled by hand.
**Models:** qwen3:1.7b and qwen3:4b (Apache-2.0), local through Ollama, temperature 0. Cost per call: $0.

## Headline

| Setup | Accuracy | Non-English | Escalated | Latency per ticket (p50 / p95) | Output tokens per ticket |
|---|---|---|---|---|---|
| qwen3:1.7b alone | 93.0% (53/57) | 100% (18/18 + 4/4 hard) | – | 2.6 s / 4.0 s | 312 |
| qwen3:4b alone | 98.2% (56/57) | 100% | – | 12.4 s / 23.1 s | 1,076 |
| **routed** (1.7b, 4b below 0.95 confidence) | **96.5% (55/57)** | 100% | 39 of 57 (68%) | about 2.6 s or 15 s | – |

Accuracy is from the recorded answers the tests replay (`eval_runner run ... --task ticket_ai.evaluate:<setup>`).
Latency is from a live run on an idle machine (`--repeats`); the recorded runs were slower because other jobs
shared the GPU. Every answer was one of the eight labels (the `in_set` scorer: 100% for all three setups).

**Recommendation:** run the routed setup. It gets within two points of the 4B model and answers a third of
tickets in under three seconds. If the backlog run's time matters more than two points, run the 1.7B model
alone. Either way, an agent confirms the tag; nothing is auto-closed on it.

## Stability: the same ticket, five times

At temperature 0 a model should give the same answer every time. Measured live (1.7B: all 57 tickets five times;
4B: 12 tickets three times):

| Model | Agreement rate | Tickets with a changing answer |
|---|---|---|
| qwen3:1.7b | 99.3% | 2 of 57: t10725 (howto; once "refund"), t90003 (sso; once "login") |
| qwen3:4b | 100% | 0 of 12 |

The 1.7B model's live accuracy over the five runs was 95.8%, against 93.0% for the single recorded run: with
57 tickets, one ticket is 1.75 points, so a difference of two or three points between runs is noise, not
progress. **Read any change smaller than about 4 points on this set as "no change"**; to measure finer than
that, the golden set needs a few hundred tickets.

## Where it goes wrong

| Ticket | Expected | 1.7B says | 4B says | Why |
|---|---|---|---|---|
| t10008 | refund | billing | refund | subject asks for a partial refund; body: "charged for onboarding that never happened" |
| t11777 | integration | bug | integration | "updates arrive at our webhook before ticket.created", "API answers 429": reads like a defect |
| t90002 (hard) | refund | billing | refund | subject "Question about my invoice", body asks for the money back |
| t90003 (hard) | sso | login (once sso) | sso | subject "Can't log in", body about Okta single sign-on |
| t10568 | billing | billing | howto | subject "How do I change the card on file?" (a how-to), body about seats on the invoice |

The pattern: the small model follows the subject and surface words; the 4B model reads the whole ticket. Two of
the five are arguably both right (t90002, an invoice and a refund; t10568, a how-to about billing). Before trusting the scores further,
someone from Helios support should review the expected labels of these five, and of the "howto" and "bug"
categories, where the boundary is fuzziest.

## What routing on confidence does

The 1.7B model reports a confidence of 0.7-1.0 for everything, right or wrong; its four mistakes came with
0.9 or 1.0. A threshold of 0.6 escalates nothing; 0.95 escalates 68% of tickets, fixes three mistakes and
introduces one (t10568). Self-reported confidence is a weak signal. A better trigger to try next: escalate
when the two fastest signals disagree (for example the 1.7B label against the seed-style keyword tags).

## The bug this report caught

The first prompt (the course's starter) said "If the ticket is not written in English, use the label 'other'"
and the label field accepted any string. On that version:

- the **4B model** obeyed: accuracy on non-English tickets 40% (de) to 25% (pt), 80.7% overall, and 6 answers were
  "other", a label that does not exist;
- on several tickets the 4B model never answered: it argued with the instruction in its reasoning ("Wait, no, the
  user's instruction says ...") for more than 22,000 tokens until the call timed out;
- the **1.7B model ignored the instruction** and tagged every non-English ticket correctly. A stronger model
  follows a bad prompt more faithfully; a test on the small model alone would have missed the bug.

Total accuracy hid it: 80.7% looks like "needs tuning". The per-language breakdown showed whole languages failing.

## How to reproduce

```bash
export PYTHONPATH=projects/p05-classify/solution/src
LLM_MODE=replay uv run python -m eval_runner run projects/p05-classify/data/golden.jsonl \
  --task ticket_ai.evaluate:routed --scorer exact --scorer in_set \
  --labels login,sso,billing,refund,integration,bug,data,howto --out runs/routed.json
uv run python -m eval_runner run projects/p05-classify/data/golden.jsonl --task ticket_ai.evaluate:small --repeats 5
```

The tests hold these numbers in place: `test_p05_golden.py` fails if English accuracy drops below 85% (1.7B) or
90% (4B), non-English below 90%, or the routed setup below 90%.
