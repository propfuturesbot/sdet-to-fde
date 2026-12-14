# Helios Support: reply assistant, first version (scope)

Version 2, after the discovery call. Owners named below have read this page.

## Problem, in Helios's numbers

Helios Support received **2,500 tickets in the last 120 days** (about 21 a day, 625 a month), handled by six
tier-1 agents and two tier-2 specialists. The **median first response is 9.6 business hours** against a
published target of 4. **18% of tickets are escalated** to tier 2, most of them refund and billing questions
that tier 1 could answer with the right policy in front of them. Refunds are the largest topic (417 tickets,
17%), then billing (404) and login (383). 15% of tickets are not in English (Spanish 137, French 85,
German 82, Portuguese 66). Support costs **$11.80 per solved ticket** (finance, last quarter).

## First version

An assistant inside the agent console that, for every new **English** ticket, drafts a first reply from the
help centre and the ticket history. An agent reads, edits and sends every draft; nothing is sent
automatically. Refund tickets get a draft too, but the refund itself stays with the agent and the existing
approval rule (over $200 needs a team lead). The model runs inside Helios's own cloud account.

## Out of scope (first version)

- Sending any reply without an agent (no auto-send, no auto-close).
- Issuing, approving or changing refunds.
- Tickets in Spanish, French, German and Portuguese (370 in 120 days): they keep today's queue.
- Phone tickets' call notes, the billing system, and changes to the help centre articles.
- Any model hosted outside Helios's cloud account.

## Requirements

- R1: Drafted first replies for English tickets
  - Owner: Maya Chen (Head of Support Operations)
  - Metric: median first-response time on English tickets, business hours
  - Baseline: 9.6 hours
  - Target: <= 4 hours over the 4-week pilot
  - How we test: replay the 120-day seed through the mock helpdesk with drafts on and compute the median
    from created_at to first public reply; in the pilot, the same query runs weekly on the helpdesk export
- R2: Fewer escalations to tier 2
  - Owner: Maya Chen (Head of Support Operations)
  - Metric: share of tickets escalated to tier 2, %
  - Baseline: 18%
  - Target: <= 12% over the 4-week pilot
  - How we test: count tickets tagged escalated / all tickets in the weekly helpdesk export, compared with
    the 4 weeks before the pilot
- R3: Refund replies stay with an agent
  - Owner: Tom Reyes (Finance Business Partner)
  - Metric: share of refund-tagged replies sent without an agent approval, %
  - Target: 0%
  - How we test: audit log query for refund-tagged replies with no approving agent id; a test asserts the
    console never offers a send button without an agent session
  - Conflicts with: R1
  - Resolution: agreed on the discovery follow-up (Maya Chen, Tom Reyes): refunds get drafts but never
    auto-send in the first version; R1's target still includes refund tickets
- R4: No ticket text leaves Helios's cloud account
  - Owner: Ana Lindqvist (IT and Security Lead)
  - Metric: requests carrying ticket text to model endpoints outside Helios's cloud account, count
  - Target: 0 requests
  - How we test: egress log check for the pilot weeks, plus a test that the model client refuses any
    endpoint not on the allow-list
- R5: Lower cost per solved ticket
  - Owner: Tom Reyes (Finance Business Partner)
  - Metric: support cost per solved ticket, USD
  - Baseline: $11.80
  - Target: <= $10.50 in the first full month after the pilot
  - How we test: finance's monthly report: agent hours x loaded rate / solved tickets, compared with the
    baseline quarter

## Risks

- Drafts that quote the old 14-day refund window (two help articles disagree; the 30-day one is current).
  Mitigation: fix or retire the stale article before the pilot; eval set includes refund-window questions.
- Agents send drafts without reading them. Mitigation: sample 20 sent drafts a week for review (Maya Chen).
- Personal data in ticket bodies (emails, phone numbers, order ids) reaching logs. Mitigation: redact before
  logging; R4's egress check.
- The 9.6-hour baseline comes from a dashboard nobody has re-checked. Mitigation: recompute it from the
  export in week 1 before judging R1.

## Owners

| Area | Owner |
|---|---|
| Scope sign-off, R1, R2, pilot agents | Maya Chen, Head of Support Operations |
| R3, R5, refund policy | Tom Reyes, Finance Business Partner |
| R4, hosting, access | Ana Lindqvist, IT and Security Lead |
| Build, tests, weekly report | the FDE |
