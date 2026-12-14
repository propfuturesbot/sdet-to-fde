# Known limits

What the four services cannot do, and what they do less well than the headline numbers suggest. Each limit
names the evidence, so you can check it is still true after a change. Read this before promising anything
to a customer or to Helios leadership.

## What it cannot do

- **Tagging cannot be the last word.** It tags 55 of 57 test tickets right with routing (96.5%), so about
  one ticket in thirty gets the wrong topic. An agent confirms every tag; nothing is closed or routed to a
  queue on the tag alone. Evidence: [the eval report](eval-report.md).
- **The assistant is not ready for customers.** It answered one question the help centre cannot answer
  ("In which city is the EU data region hosted?" answered "Dublin", with citations) and one answer was
  scored 1 out of 5 by a person. It is approved for agents only, as drafts with their sources. Evidence:
  [go / no-go](../../p06/go-no-go.md), regression case `q41`.
- **The assistant cannot tell that an article is stale** unless a newer document on the same topic says
  otherwise. Retiring old articles at the source is the only fix.
- **The refund agent cannot move money.** It proposes; a person approves. There is no "small refunds are
  automatic" rule, and adding one is a new, separately tested change. Evidence:
  [risk register](../../p07/risk-register.md), "What must never run without approval".
- **The refund agent's words are not checked, only its actions.** It can tell a customer something wrong
  (promise a refund a person later rejects). The approval screen shows what the customer was told.
- **The ticket sync stops on a schema change.** When Helios changes a field (for example `requester` becoming
  an object), the sync stops and names the field rather than storing half-read tickets. A person updates the
  mapping. That is deliberate.

## What it does less well

- **The small tagging model reads the subject line, not the whole ticket.** Its four mistakes (t10008,
  t11777, t90002, t90003) all follow the subject. Routing sends uncertain tickets to the larger model, but the
  small model's confidence is 0.9 or 1.0 even when it is wrong, so routing on confidence is a weak signal.
  Evidence: [accuracy report](../../p05/accuracy-report.md), "What routing on confidence does".
- **Small differences in accuracy are noise.** The golden set has 57 tickets; one ticket is 1.8 points. A
  change of less than about 4 points is "no change" until the set has a few hundred tickets.
- **Routing is slow for most tickets.** Two thirds of tickets (39 of 57) go to the larger model at the 0.95
  threshold: about 2.6 s per ticket for the small model alone against about 15 s when a ticket is escalated.
- **The assistant sometimes adds a false sentence about "older" documents** (`q29`, `q32`) after the fix that
  makes it prefer the newest policy. The facts stay right; groundedness flags the sentence.
- **The automatic judge is lenient.** It agrees with people exactly 57% of the time (kappa 0.40) and once gave
  5 out of 5 to an answer that opened with a stale "No". Use it for trends between releases, never for a
  release decision on its own.
- **The refund agent can be talked into asking for the wrong thing.** In 30 recorded injection attempts the
  model asked for a refund once; the policy check refused it. Code, not the prompt, is the defence.
