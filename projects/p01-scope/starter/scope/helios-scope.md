# Helios Support: AI assistant (scope)

First draft, written straight after the discovery call.

## Problem, in Helios's numbers

Helios Support received 2,500 tickets in the last 120 days. First responses are slow (median 9.6 business
hours against a target of 4) and 18% of tickets are escalated to tier 2. Refunds are the largest topic
(417 tickets). Support costs $11.80 per solved ticket.

## First version

An AI assistant that answers tickets for the support team, including refund tickets, so customers hear back
sooner and agents spend less time on repeat questions. Everyone on the call agreed with this, and both the
operations and finance goals below are met by it.

## Out of scope (first version)

- Tickets in Spanish, French, German and Portuguese.
- Changes to the billing system.

## Requirements

- R1: The assistant should make support feel faster and smarter
  - Owner: Maya Chen (Head of Support Operations)
  - Metric: how support feels to customers
  - Target: better than today
  - How we test: ask the team after launch whether support feels faster
- R2: Answer refund tickets without waiting for an agent
  - Owner: Maya Chen (Head of Support Operations)
  - Metric: share of refund tickets closed without an agent, %
  - Target: >= 60%
  - How we test: count refund-tagged tickets closed with no agent reply in the weekly helpdesk export
- R3: Keep refund decisions with people
  - Owner: Tom Reyes (Finance Business Partner)
  - Metric: share of refund tickets closed without an agent, %
  - Target: 0%
  - How we test: audit log query for refund-tagged tickets closed with no agent id
- R4: No ticket text leaves Helios's cloud account
  - Owner: TBD
  - Metric: requests carrying ticket text to model endpoints outside Helios's cloud account, count
  - Target: 0 requests
  - How we test: egress log check for the pilot weeks
- R5: Lower cost per solved ticket
  - Owner: Tom Reyes (Finance Business Partner)
  - Metric: support cost per solved ticket, USD
  - Target: <= $10.50 in the first full month after the pilot
  - How we test: finance's monthly report: agent hours x loaded rate / solved tickets

## Risks

- The model might give wrong answers.

## Owners

| Area | Owner |
|---|---|
| Everything | Maya Chen, Head of Support Operations |
