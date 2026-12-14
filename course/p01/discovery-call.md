# The Helios discovery call (transcript)

Lessons 1.20 and 1.21. A video call, Tuesday, 55 minutes, lightly edited. Read it twice: once for the story,
once with a pen, marking every number (and its source), every requirement, every owner and every place two
people want different things.

**On the call**

- **Maya Chen**, Head of Support Operations, Helios Support (sponsor)
- **Tom Reyes**, Finance Business Partner for Support
- **Ana Lindqvist**, IT and Security Lead
- **FDE**, you

---

**FDE:** Thanks for making the time. I have read the help centre and looked at a 120-day ticket export, so I
will skip the basics. I'd like to spend most of the hour on what happens to a ticket today, and leave
fifteen minutes at the end to agree what "this worked" would mean. Maya, could you walk me through the last
ticket you looked at yourself?

**Maya:** Sure. This morning: a Team-plan customer, charged twice for a seat. It came in by email at about
eight. Nobody touched it until just after one, because the morning queue was full of weekend tickets. The
agent who picked it up checked the order, saw the duplicate, and escalated it to tier 2, because a refund
over the agent's comfort level goes up. Tier 2 refunded it at four. So, eight hours to a first reply for a
five-minute problem.

**FDE:** Is that typical, or a bad day?

**Maya:** Typical. Our median first response is about nine and a half business hours. We publish four.

**FDE:** Where does the nine and a half come from?

**Maya:** The dashboard in the helpdesk. It is business hours, Monday to Friday, eight to six.

**FDE:** Has anyone checked the dashboard against the raw export?

**Maya:** ...No. I assume it's right.

**FDE:** I'll recompute it from the export in the first week, then. If it is right, nothing changes. If it
is wrong, we want to know before we promise anything against it. How many tickets is that a week?

**Maya:** About a hundred and fifty. The export you have says 2,500 in 120 days, which sounds right.

**FDE:** And who handles them?

**Maya:** Six tier-1 agents, two tier-2 specialists. Tier 1 replies and solves what they can. Tier 2 gets
refunds over two hundred dollars, billing disputes and anything technical about SSO or the API.

**FDE:** What share goes to tier 2?

**Maya:** Eighteen percent last quarter. That's the other number I'd like to move. Most of those don't need
tier 2. They need someone who knows the refund policy and has the order open. My tier-1 people are good,
they just don't have the answer in front of them, so they escalate to be safe.

**FDE:** When they're not sure about the policy, where do they look?

**Maya:** The help centre. And, honestly, a spreadsheet Priya on tier 2 keeps, "Refund cases", with the odd
ones and what we decided.

**FDE:** Is that spreadsheet the real policy?

**Maya:** For edge cases, yes. When Priya is on holiday, escalations go up.

**FDE:** That's useful. I'll ask for read access to it, with your permission. What about languages?

**Maya:** About fifteen percent isn't English. Spanish mostly, then French, German, Portuguese. We have one
agent who reads Spanish. Everything else goes through a translation tool and takes twice as long.

**FDE:** Tom, from where you sit, what does support cost, and what worries you?

**Tom:** We work it out at eleven eighty per solved ticket: agent hours times the loaded rate, over solved
tickets, last quarter. Leadership wants that down. So yes, anything that lets the same team solve more
tickets helps.

**FDE:** And the worry?

**Tom:** Refunds. Every refund is money out of the door. Last year we tried a macro that pre-filled refund
replies, and in one month we issued about forty refunds that shouldn't have gone out. Outside the window,
or already refunded once. That was roughly six thousand dollars, and a very unhappy CFO. So whatever you
build, a machine does not decide refunds. A person approves every one.

**Maya:** But refunds are the biggest topic we have. If the assistant can't touch them, it misses the
point. I'd want it to answer the simple ones on its own, "your refund was issued on the fourth, here's the
reference", and close them. That's where my first-response time goes.

**Tom:** Close them without anyone looking?

**Maya:** The simple ones, yes. Say sixty percent of refund tickets.

**Tom:** And I'm saying zero percent of refund decisions without a person.

**FDE:** Let me make sure I've got both of these right, because they're both reasonable and they pull in
opposite directions. Maya, you want refund tickets answered without waiting for an agent, because they're
seventeen percent of volume and they drive the response time. Tom, you need every refund decision approved
by a person, because a wrong refund costs real money and you've been burned once. Is that fair?

**Maya:** Fair.

**Tom:** Fair.

**FDE:** I won't decide between you on this call, and I don't think I should. I'll write both goals into
the scope next to each other with the trade-off spelled out, and we decide together before anything is built.
One question that might help: of those refund tickets, how many are a decision ("can I have a refund?") and
how many are a status question ("where is my refund?")?

**Maya:** I don't know. More status than decisions, I'd guess.

**FDE:** I can count that from the tags and the text in the export. If most are status questions, the
conflict may be smaller than it sounds. Ana, I have been saving the hardest part for you.

**Ana:** Probably. My position is simple. Ticket bodies contain customer data: email addresses, phone
numbers, order numbers, sometimes worse. None of it may go to a third-party model provider. Not for
training, not for "processing", not at all. We have contracts with our own customers that say so.

**FDE:** Is that written down as a policy I can read?

**Ana:** The data processing addendum, section four. I'll send it.

**FDE:** Thank you. Does "third party" include a model hosted in your own cloud account?

**Ana:** No. If it runs in our account, in our region, and we hold the keys, it's ours. That's allowed. A
call to an outside API with ticket text in it is not.

**FDE:** And logs? If our service logs a prompt for debugging, the ticket text is in the log.

**Ana:** Then the log is customer data too, and it stays in our account with thirty-day retention. I'd
rather you redact before you log.

**FDE:** Understood. Who would approve the hosting setup?

**Ana:** Me. And nothing reads tickets in production until I've seen the egress rules.

**FDE:** Good. Then let me ask the question I always end with. Six weeks from now, what number tells each of
you that this worked? Maya?

**Maya:** Median first response under four hours. And escalations down, say to twelve percent.

**FDE:** Measured from the helpdesk export, same definition as today?

**Maya:** Yes.

**FDE:** Tom?

**Tom:** Cost per solved ticket below ten fifty, a month after the pilot. And zero wrong refunds caused by the
tool.

**FDE:** Ana?

**Ana:** Zero ticket text leaving the account. I'll want to see that proven, not promised.

**FDE:** That one I can test directly: the egress logs, and a test that the client refuses any endpoint not on
an allow-list. Last question: who signs off the scope?

**Maya:** Me, with Tom and Ana each owning their own line.

**FDE:** Then here's what happens next. By Thursday I'll send a one-page scope: the problem in your numbers,
a first version small enough to ship in a few weeks, what's out of scope, the risks, and for each goal an
owner, a number and how we will test it. The refund question will be in there as an open decision, with
the status-versus-decision count. Maya, could you send the dashboard query or the export it reads? Ana, the
addendum. Tom, the cost model, so I compute cost per ticket the way you do.

**Tom:** Will do.

**Maya:** One more thing. Can it make support feel faster and smarter? That's what my team actually wants.

**FDE:** I hear that, and I'll keep it in mind. I can't test "feel", though, so in the scope I'll write it as
the response-time and escalation numbers you just gave me. If there's something else behind "smarter", tell me
and I'll find a number for it.

**Maya:** Fair enough.

---

*End of transcript.*
