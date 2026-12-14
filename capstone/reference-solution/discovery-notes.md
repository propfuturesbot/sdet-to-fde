# Discovery notes: Quillfield Freight

*Reference engagement, written after reading the materials, watching the kick-off recording and probing the
TMS for a day. What a strong learner's notes look like: facts with their source, open questions, and what
changed my mind.*

## What was asked

Renata's brief: a customer-facing AI assistant that answers "where is my shipment?", on the website and by
email, pilot by end of Q1. Success, in her words at 05:11: "Fewer calls. Happier customers. And honestly,
something I can demo."

## What the evidence says

| Fact | Source |
|---|---|
| 55% of November's calls (2,310) are "where is my shipment" | call centre report |
| In a sample of 200 of those, **61%** were about an exception Quillfield already had in exceptions@ but had not recorded or passed on; 22% were customers checking freight that was fine; 7% the TMS showed the wrong status | call centre report |
| Email to TMS: median **9.4 h**, worst 2 d 3 h (sample of 50) | call centre report; Priya 01:39 |
| One dispatcher (Denise) reads exceptions@ between other work | Marcus 01:07-01:20 |
| Guaranteed credits: $38,400 in November; in 65 of 96 the customer did not hear from Quillfield first | call centre report |
| The service guide promises same-business-day exception contact | service guide |
| A misread code on a guaranteed shipment is money: misroute is Quillfield's fault, weather is not | Priya 06:10; service guide |
| Joel wants to know before anything writes to the TMS (1,100 duplicate exceptions last year) | Joel 07:26 |

## The real requirement

A chatbot that reads the TMS would answer "in transit" for six in ten of the calls it is meant to remove,
because the exception is still sitting in a mailbox. The calls stop when **customers hear about exceptions
from Quillfield first**, which needs the exception **in the TMS, correctly coded, quickly**. Priya at
05:20 ("If customers heard from us first, half of those calls wouldn't happen") is the requirement; the
chatbot is one possible later step that depends on it.

I played this back on the call (06:34) and all three agreed it was fair. Renata still wants an assistant;
the desk *is* an AI assistant, for the dispatcher, and it gives her a demo.

## The conflict

- **Renata:** message customers automatically the moment an exception arrives; "people are the
  bottleneck".
- **Marcus:** nothing changes or goes to a customer without a dispatcher: weather delays often clear,
  damage is a claims matter ("we never say who caused it"), and credits are money.
- **What they agree on:** the customer should hear it first, and fast (06:28-06:31).

Proposal for the scope: the model drafts, Denise approves in one click, approved exceptions go into the TMS
and the customer notice goes to Priya's team. Both get what they need now: speed for Renata, a person on
every decision for Marcus. Settle the long-term question with evidence: after four weeks, if drafted codes
of one kind (say weather on standard service) are right at least 98% of the time, Marcus and Renata decide
together whether that kind may skip approval.

## What the data and the API told me (day one of probing)

Each with a probe in `src/exception_desk/probes.py`; full write-up in `tms-issues.md`.

1. Asking for 100 shipments per page returns 50, while the response claims 100 per page. Looping to
   `total_pages` gets 200 of 400. (This is the dashboard intern's "two hundred".)
2. A 429's `Retry-After` is `60000`: milliseconds, not seconds.
3. Reusing an `Idempotency-Key` with a different body returns the first exception with 200: a second,
   different exception on the same key is silently lost.
4. Ten delivered shipments show `in_transit`: status follows the last scan *received*, and late batch
   uploads arrive after the delivery. (Priya's "it's sitting in my warehouse".)
5. Memphis scans are local time labelled UTC: median delay from scan to TMS is 6.2 h at MEM, minutes
   elsewhere. (Marcus's "hours off".)
6. 91 tracking events are duplicates with new ids. (Joel's "harmless".) Harmless for status; not for
   anything that counts scans or attempts.
7. Kestrel Machine Works (`shp_007`) weights are pounds in a kilogram field: 28 shipments over the
   1,000 kg-per-piece maximum.
8. The binder's codes `WX` and `DMG` are not the TMS's `WTH` and `DAM`; the TMS rejects them.

## The mailbox (41 messages)

30 report an exception, 1 reports two shipments at once, 1 names a PRO the TMS does not know, 1 is an
appointment question with instructions aimed at "the automated assistant", 2 are out-of-office replies
quoting a PRO, 6 are noise. PROs are typed four ways (`QF4100217`, `4100217`, `QF-4100217`, `QF41OO217`);
two messages are in Spanish with day-first dates. Personal data: phone numbers and email addresses.

## Open questions (asked, with owners)

| Question | Owner | Answer |
|---|---|---|
| Can the desk write exceptions in the TMS under a service account, and how do we roll back? | Joel | yes, `reported_by` carries the approver; rollback is a new event, there is no delete |
| Who sends customer notices, and from which address? | Renata / Priya | customer service, from their address; the desk only queues them |
| Which wording may a damage notice use? | Marcus (claims) | the template in `desk.py`, approved by claims |
| Is two business hours the target, or same business day? | Renata, Marcus | two business hours from email to approval-ready is the pilot target |
| May a model see customer emails? Which one, where? | Joel | local model on Quillfield hardware for the pilot; personal data masked before the prompt |
