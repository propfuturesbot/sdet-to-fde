# The behavioural round: stories about customers, conflict and evidence (lesson 12.14)

Behavioural questions ("Tell me about a time when ...") test what you did when it was hard. For FDE roles
the questions cluster around three themes: **customers** (a difficult one, a surprising need, saying no),
**conflict** (with a colleague, a customer, a deadline) and **evidence** (a decision you made with data, a
time you were wrong). Prepare one story for each theme, plus two spares, and you can answer most questions
by adapting one of them.

## The template: STAR, with the weight in the right place

| Part | Share of the answer | What to say |
|---|---|---|
| **Situation** | 15% | where, when, who; one or two sentences |
| **Task** | 10% | what you were responsible for, which is not the same as what the team did |
| **Action** | 50% | what *you* did, in order, including what you considered and rejected |
| **Result** | 15% | what changed, with a number if there is one |
| **Reflection** | 10% | what you would do differently, or what you now do every time |

Two minutes is about right. Most weak answers spend a minute on the situation and twenty seconds on what they
did. Most strong ones say "I", name a decision, and end with something they learned.

Before the interview, write each story in this form:

```text
Theme:            customers / conflict / evidence
Question it fits: (three ways it might be asked)
Situation:
Task:
Action:           1.
                  2.
                  3.
Result:           (the number)
Reflection:
```

## Story 1: customers (fictional)

*Fits: "Tell me about a difficult customer." "A time a customer asked for the wrong thing." "A time you
had to say no."*

> **Situation.** At a logistics company, a large retail client told us our shipment status feed was "broken"
> and asked for an hourly CSV export instead, to load into their own system.
>
> **Task.** I was the QA engineer on the feed. My manager asked me to find out what was wrong before the
> team built the export.
>
> **Action.** First I asked for thirty minutes with the person who used the data, not the account manager.
> Their operations analyst showed me the problem: about one shipment in fifty showed "delivered" in our feed
> but "in transit" in their system. I pulled a week of their failures and compared them with our events.
> Every mismatch was a shipment that had two status updates within the same second. Their loader sorted by
> timestamp only, so the older update sometimes won. A CSV export would have had the same problem. I wrote
> it up in one page with five examples, and proposed two fixes: we add a sequence number to each event,
> and they sort by it. I tested our side against their replayed week before we released it.
>
> **Result.** Mismatches went from about 2% to zero in the following month, the export was never built, and
> the client asked for the same analyst-to-engineer session on their next integration.
>
> **Reflection.** Now, when a customer asks for a specific solution, I ask to see the problem first, with the
> person who has it.

## Story 2: conflict (fictional)

*Fits: "A disagreement with a colleague." "A time you pushed back." "A time you were under pressure to
ship."*

> **Situation.** Two days before a release, a developer wanted to ship a change to payment retries that I
> thought could charge some customers twice.
>
> **Task.** I owned release sign-off for payments. He owned the change, and he was under pressure from the
> product manager to ship it.
>
> **Action.** I did not argue in the release channel. I asked him for twenty minutes and came with a
> reproduction: a test that timed out the first request after the charge had succeeded, and showed the
> retry charging again. He agreed it was real, but thought it was rare. Rather than debate how rare, we
> looked at the last month's logs together: 31 timeouts after a successful charge. We agreed on a smaller
> fix that could ship on time, an idempotency key on the retry, and I wrote the test for it that evening.
> I told the product manager the release would go out with a reduced change, and why, in two sentences.
>
> **Result.** It shipped on the planned day. Duplicate charges in the following quarter: zero, down from an
> estimated 30 a month.
>
> **Reflection.** Bring evidence that can be checked, not an opinion. And argue about the fix, not the person.

## Story 3: evidence (fictional)

*Fits: "A decision you made with data." "A time you were wrong." "How do you know your work worked?"*

> **Situation.** My team planned to add a test environment for an insurance client's integration, which
> would cost about three weeks of work, because "the integration keeps breaking".
>
> **Task.** I was asked to scope the environment. First I wanted to know what "keeps breaking" meant.
>
> **Action.** I went through six months of incidents for that integration: 22 in total. I sorted each one
> by root cause. 15 were the client's API changing a field without notice, 4 were our bugs, and 3 were
> network problems. A test environment would have caught at most the 4. I proposed a contract test instead:
> a nightly job that called the client's sandbox and checked the response shapes we depended on, and alerted
> the team and the client's contact when one changed. I was wrong about one thing. I assumed the sandbox
> matched production, and the first alert was for a sandbox-only field. We added a monthly check that the two
> agreed.
>
> **Result.** It took four days, not three weeks. In the next six months it caught 9 schema changes before
> they reached production, and incidents on the integration fell from 22 to 5.
>
> **Reflection.** Before building the fix someone asked for, count the incidents by cause. And say when you
> got something wrong. It made the client trust the alerts.

## Questions to have a story for

| Theme | Questions |
|---|---|
| Customers | a difficult customer; a customer who asked for the wrong thing; saying no to a customer; building trust quickly |
| Conflict | a disagreement with a colleague; pushing back on a deadline; a decision you disagreed with but carried out |
| Evidence | a decision made with data; a time you were wrong; how you knew a project worked |
| Ownership | something you fixed that was not your job; a failure that was yours |
| Learning | learning a new domain fast; what you did to move toward FDE work (this course is your answer) |
