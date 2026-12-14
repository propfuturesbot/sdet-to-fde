# Before the call: what to read about Helios Support

Lessons 1.3 and 1.4. You have one hour with three people at Helios on Tuesday. Every minute they spend telling
you something you could have read is a minute they do not spend on what only they know. Spend two hours
reading first, and write down what you learned and what you still need to ask.

## 1. Their public footprint (lesson 1.3)

| Read | What to look for | Write down |
|---|---|---|
| The product site and pricing page | Plans (Starter, Team, Business), who buys them, what support each plan promises | Which customers matter most: Business accounts open three times as many tickets per account |
| The public help centre (`/help`) | Topics, how current the articles are, any contradictions | Refund window: one article says 14 days, a newer one says 30. Which one do agents quote? |
| The policy PDFs (`/help/files/`) | SLAs, refund policy, data retention | The first-response target they publish (4 business hours) |
| Job postings | Roles they are hiring, the tools named in them | "Support agent, Spanish or German" tells you non-English volume is a pain |
| Status page and changelog | Recent incidents, how often they ship | A spike in tickets you may see in the data |

## 2. Their systems and data (lesson 1.4)

Ask for read access, or a sample export, before the call. You want to recognise the systems by name when
people mention them.

- **Helpdesk** (the Helios console and its API): tickets with status, priority, channel, language, tags,
  timestamps. This is the source of truth for volumes and response times.
- **Billing** (a separate database): counts billable tickets per account per day. It does not agree with the
  helpdesk on every number; note that, and do not try to resolve it on the call.
- **Orders and refunds**: what an agent looks up when a customer asks "where is my refund?".
- **Help centre**: the articles an assistant would draw on.

From a first look at the 120-day export you can already say: about **2,500 tickets** (21 a day), **85%
English** and the rest Spanish, French, German and Portuguese, the four channels roughly equal, and **refunds
the largest single topic** (417 tickets). Bring these numbers to the call and ask people to correct them.
Numbers you bring get corrected; numbers you ask for get estimated.

## 3. System-design thinking in discovery

An FDE sketches the system while still listening. Three questions shape the design more than any feature
request does, and all three can be answered in discovery:

1. **Volume becomes load.** 2,500 tickets in 120 days is about 21 a day. Even if Monday morning brings three
   times the average, that is a few tickets an hour: one model call per new ticket is a trivial load. The
   design driver here is not throughput, so you can choose a simple synchronous call over a queue. Write the
   arithmetic down: it is the reason you did not build something bigger.
2. **Data flows.** Draw where a ticket goes: customer → helpdesk → (new) assistant → model → draft back to the
   console → agent → customer. Every arrow is an integration to build, test and monitor. Every system an
   arrow touches is a person to ask for access.
3. **Where personal data goes.** Ticket bodies contain email addresses, phone numbers and order ids. Mark
   every arrow that carries ticket text. Each one is a question for the security lead: may this data cross
   this line? The answer ("not to a third-party model") can remove whole designs before you write code.

## 4. Your prep sheet (one page)

- What I know, with numbers and where each number came from.
- What I assume and need confirmed.
- Who is on the call, what each one is likely to want, and where they may disagree.
- My question list (see `question-list.md`).
