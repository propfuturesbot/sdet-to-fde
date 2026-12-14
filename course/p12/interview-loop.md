# The interview loop (lessons 12.7 to 12.13)

## The rounds and what each one tests (12.7)

Most FDE loops have five to seven rounds over one to three weeks. Names vary; the skills tested do not.

| Round | Length | What it tests | How to prepare |
|---|---|---|---|
| Recruiter screen | 30 min | that your story fits the role; logistics (pay, travel, location) | the two-minute story below; your checklist from `before-you-apply.md` |
| Hiring manager | 45 min | why this job, how you work with customers, one project in depth | one portfolio project you can talk about for 20 minutes |
| Practical integration task | 60 to 120 min, live or take-home | building against a real-looking API under time pressure: pagination, errors, idempotency, tests | `projects/p12-interview/tasks/task1-integration/` |
| SQL and data | 45 to 60 min | joins, aggregation, window functions, and noticing what the data gets wrong | `projects/p12-interview/tasks/task2-sql/` |
| System design | 45 to 60 min | designing for a customer's constraints; cost; failure; how you will know it works | `projects/p12-interview/tasks/task3-design/` and `system-design-under-constraints.md` |
| Case decomposition or customer role play | 45 min | turning a vague request into a plan; asking before solving; talking to non-engineers | the method below |
| Behavioural | 45 min | customers, conflict, evidence, ownership | `behavioural-stories.md` |

Every round is also testing one thing that is not on the list: **do you ask before you build?** FDEs who
start coding before they understand the problem cost customers money. Interviewers reward the question that
changes the design.

## The recruiter screen: your story in two minutes (12.8)

The recruiter asks, "Tell me about yourself." They want to know whether to put you forward, and they are
listening for four things: where you are now, why you are moving, evidence that you can do the job, and
that you know which job it is.

**Template (about 250 words, two minutes spoken):**

1. **Now (20 seconds).** "I'm a [title] at [kind of company], where I [the one thing you do that matters
   most to this role]."
2. **The thread (30 seconds).** "The part of my work I've enjoyed most is [customer-facing, integration,
   data] work, for example [one specific thing, with a number]."
3. **The move (30 seconds).** "Over the last [months] I've been building toward FDE work on purpose: [what
   you built], which is public on GitHub."
4. **Why this role (20 seconds).** "Your role caught my attention because [one specific thing from the
   posting], which is the work I want to do more of."
5. **Hand back (5 seconds).** "Happy to go into any of that."

**Example (fictional):**

> "I'm a senior QA engineer at a payments company, where I own testing for merchant onboarding, which is the
> integration between our platform and our clients' systems.
>
> The part of that work I've enjoyed most is working with the client directly. Last year I ran acceptance
> testing on site with three enterprise clients, and turned their complaints into eleven written
> requirements, nine of which shipped before go-live. I also traced a billing mismatch to a retry that
> created duplicate merchants, and fixed it with the backend team.
>
> Over the last four months I've been building toward forward deployed work on purpose. I built an API sync
> that survives rate limits and outages, a reconciliation that explains every difference between two
> systems, and an LLM agent that issues refunds with human approval and can never pay twice. It's all public
> on GitHub with tests.
>
> Your posting caught my attention because the FDEs own integrations through to production and carry
> on-call for them. That's the part I want to do more of. Happy to go into any of that."

Practise it out loud with a timer until it is under two minutes without notes. Then prepare short answers to
the follow-ups that come next: "Why leave QA?" ("I'm not leaving it. Testing is how I'll build systems
customers can trust."), your pay range, travel, notice period and work authorisation.

## The practical integration task (12.9)

Spend the first 10% of the time asking and reading, write the tests that define "correct" before the code,
build the smallest correct core, and leave five minutes to say what you did not do. The full worked example,
with timings, is `projects/p12-interview/tasks/task1-integration/WORKED_ANSWER.md`.

## Timed SQL (12.10)

Say the grain of the answer, build it with CTEs one idea at a time, name the traps (ties, NULLs, rows with
no match, boundaries, time zones, duplicates), and check one number by hand. The two practice problems and
their reasoning are in `projects/p12-interview/tasks/task2-sql/`.

## Case decomposition (12.12)

The interviewer gives a vague problem: "Our support costs are too high. How would AI help?" They are not
looking for an answer. They are looking for how you get from a vague request to a plan someone could fund.

**The method, in five steps:**

1. **Restate and find the decision.** What will the customer decide based on your work, and who decides?
2. **Ask for the numbers.** Volume, cost, time, error rate today. A problem without a baseline cannot be
   shown to be solved.
3. **Split the problem into parts**, so that each part is small enough to measure and could be solved on its
   own. Use the customer's process: follow one unit of work (a ticket, an order, a claim) from start to end.
4. **Pick one part to start with,** on three tests: it is big (much of the cost), it is safe (a mistake
   is cheap and visible), and it is measurable (you can tell in weeks whether it worked).
5. **Define success, the first step, and the risks,** with an owner for each.

## Thinking aloud in a decomposition interview: a worked example (12.13)

The prompt: *"We're a mid-sized online furniture retailer. Our customer service costs too much. Our CEO
wants AI. Where would you start?"*

What a strong candidate says, step by step. The interviewer's answers are in italics.

**1. Restate and find the decision.**

> "Let me check I understand. Service costs are higher than you want, and the CEO has asked whether AI can
> bring them down. So the decision is whether to invest in this, and where first. Who makes that decision,
> and is there a target, like a cost per order or a headcount plan?"
>
> *The COO decides. The target is to handle 30% more orders next year without hiring.*

> "That changes things. The goal is capacity, not cuts. So we measure contacts handled per agent, and
> customer satisfaction must not fall."

**2. Ask for the numbers.**

> "How many contacts a month, through which channels, and what are the top reasons?"
>
> *About 40,000 a month: 60% email, 30% chat, 10% phone. Top reasons: "where is my order" 35%, damaged
> items 20%, returns 15%, assembly questions 10%, the rest mixed.*
>
> "And roughly how long does each kind take an agent?"
>
> *Where-is-my-order is about 3 minutes. Damaged items about 15, because of photos, a replacement order and a
> courier claim. Returns about 8. Everything else about 5.*

> "So by agent time, not count: 'where is my order' is 35% of contacts at 3 minutes each, and damaged items
> are 20% at 15 minutes. Damaged items take almost three times the agent time. The count and the cost point
> to different places, and I'd want both on the board."

**3. Split into parts.** Follow one contact from start to finish:

> "A contact arrives, gets read and categorised, the agent looks up the order, decides, takes an action
> (reorder, refund, courier claim) and replies. Each step is a possible part:
>
> - categorising and routing: classification;
> - looking up the order and tracking: an integration with the order system and the couriers;
> - answering 'where is my order' without an agent: self-service, using the same integration;
> - for damaged items, collecting photos and filling in the courier claim: extraction and drafting;
> - drafting replies for the agent to edit: generation with retrieval over policies."

**4. Pick one, out loud, with the three tests.**

> "'Where is my order' is big (35% of contacts), safe (the answer is a fact from a courier API, and a wrong
> answer is visible and cheap), and measurable (deflection rate in two weeks). And it needs no AI for the
> answer itself. It needs an integration. AI helps to recognise the question in free text.
>
> Damaged items cost more time, but a mistake means a wrong refund or a lost courier claim, which costs real
> money. I'd do that second, with a person approving every action, the way we'd design any agent that moves
> money.
>
> So: start with 'where is my order', because it is the one we can prove in weeks. It also builds the order
> and courier integration that the damaged-items work needs anyway."

**5. Success, first step, risks.**

> "Success: 50% of 'where is my order' contacts answered without an agent, with satisfaction on those
> contacts no lower than today. That frees about 8% of total agent time. It is not the 30%, and I'd say that
> plainly: this is the first step of three, and damaged items, at about 44% of agent time, is where most of
> the capacity is.
>
> First step: two weeks to measure the baseline properly and get read access to the order system and the top
> two couriers' APIs. Risks: courier data that is late or wrong (we'd test it against 200 real orders first),
> and customers who want a person (always one click away). The owners are the service lead for the success
> measures and their IT team for API access."

**Why this works.** The candidate never named a model. They found the real goal (capacity), turned counts
into cost, chose by explicit tests, said the honest number (6%, not 30%), and ended with a first step
someone can approve on Monday.

The arithmetic, which you should be able to do on the whiteboard: agent minutes per contact on average are
0.35 x 3 + 0.20 x 15 + 0.15 x 8 + 0.10 x 5 + 0.20 x 5 = 6.75. 'Where is my order' is 1.05 of those (16%),
and damaged items 3.0 (44%). Deflecting half of 'where is my order' saves about 0.5 of 6.75, or 8%.
