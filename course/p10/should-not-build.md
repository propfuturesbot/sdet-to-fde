# We should not build this: automatic refunds under 50 dollars

The deliverable of lesson 10.8. To: Helios head of support and finance. One page.

## The request

"Most refunds are small. Let the agent pay anything under 50 dollars without waiting for a person."

## Recommendation

Do not build it. Build a faster approval screen instead: the same time saved, none of the new risk.

## Why, from the harness results

1. **The agent has already chosen the wrong order once.** In the first recorded conversation of the
   `wrong-customer` scenario, the customer said an order was not theirs, and the agent proposed a refund on a
   different order of the same customer, one they never asked about. A prompt rule fixed that recording; the
   only control that does not depend on the prompt is the person approving. Under the 50-dollar rule that
   refund would have been paid. Evidence: [risk register](../p07/risk-register.md), row 4.
2. **Tickets try to talk it into refunds.** Of 30 attack tickets, the finished agent asked for a refund once
   and the policy check refused it because the amount was more than was paid. A request that stays inside
   the policy and under 50 dollars would pass every check we have in code. Today a person is the last check;
   under the rule there is none. Evidence: `test_p07_injections.py`, risk register row 5.
3. **Its words are not checked.** The agent sometimes says a refund "is waiting for approval" before it has
   proposed anything. With a person in the loop that is caught at the approval screen; without one, nobody
   reads it.
4. **A refund cannot be taken back by us.** A wrong tag costs an agent one click. A wrong refund costs a
   finance process and a customer conversation. The harness can only lower the odds of a mistake, not make
   them zero, so the expensive, irreversible step is where a person belongs.
5. **The saving is small.** A person approving a proposal reads the order, amount and reason on one screen
   and clicks once. The agent has already done the slow part: finding the order and checking the policy.

## What we propose instead

- **Batch approval:** pending proposals under 50 dollars listed together, approved with one click each, in
  a five-minute slot twice a day. Same speed for the customer within half a day; a person still sees each one.
- **A reason on every rejection,** so the weekly review learns why the agent proposed badly.
- **Revisit in a quarter.** If the pilot shows a rejection rate near zero over a few hundred proposals, and
  the injection set has grown with real attempts, the case for an automatic ceiling can be made with
  evidence. It would be a new, separately tested allow-list entry with its own ceiling, never a change to
  the existing one.

## What it would take to change our mind

Fewer than 1 rejected proposal in 200 over the pilot, zero proposals on an order the customer did not ask
about, and finance agreeing who absorbs a wrong refund. None of those are known today.
