# Discovery

## The brief

Renata wants an AI assistant for "where is my shipment". Calls are up 30%, the board wants an AI story,
pilot by end of Q1.

## What I learned

- Half the calls are "where is my shipment" (call centre report).
- Many of these are about exceptions that are stuck in the exceptions@ mailbox. Denise types them into the
  TMS by hand, which takes hours (Priya says over nine).
- Customers find out late and get angry.
- Marcus is worried about automation. He does not want damage sent to customers.
- The TMS API has pages, a rate limit and an idempotency key.

## Decision

I will build the exception reader instead of the chatbot, because the chatbot would read wrong data. Weather
can be automatic because it is low risk; damage needs approval because of claims.

## Questions

- What does Renata think of not doing the chatbot?
- Can we post to the TMS?
