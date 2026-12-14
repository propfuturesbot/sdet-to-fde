# Demo outline: 20 minutes with Renata, Marcus, Priya and Joel

**The one sentence:** "Exceptions that took nine hours to reach the TMS are ready for Denise to approve
within minutes, and nothing changes or reaches a customer until she does."

| Minutes | What | Who it is for |
|---|---|---|
| 0-2 | The problem in their own numbers: 61% of tracking calls, 9.4 hours, $38,400 of credits | everyone |
| 2-4 | Why not the chatbot first: show QF4100004 (delivered, TMS says `in_transit`) and an exception still in the mailbox. A chatbot would say "in transit" to both | Renata |
| 4-10 | **Live:** run the desk over this morning's mailbox (the 41-message export). Show a clean proposal (weather, no customer notice), a damage proposal (neutral notice, claims wording), a guaranteed misroute flagged as a likely credit, the Spanish email with the right date, the email with instructions to "the automated assistant" (no exception, nothing done) | Marcus, Priya |
| 10-12 | Approve one. Click approve again. Show the TMS: one exception. Show the notice in customer service's queue | Joel, Priya |
| 12-15 | The numbers: code accuracy on the 35-case golden set for both models, cost (zero per call, local), what it gets wrong and why the dispatcher sees it | Priya, Marcus |
| 15-18 | What we found in the TMS: the eight issues, the two to fix first (status, idempotency) | Joel |
| 18-20 | The ask: shadow week starting Monday; the week-4 decision meeting on auto-approval, with the evidence we will bring | Renata, Marcus |

**Rehearse:** the run is replayed from the recorded answers if the model box is busy (`tests/` replay the
same cassettes), so the demo does not depend on the GPU. Have the transcript timestamps ready for "you said
at 05:20 ...".

**Do not:** demo on a guaranteed shipment you have not checked; say "AI decides"; promise the chatbot date.
