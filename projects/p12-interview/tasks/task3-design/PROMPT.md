# Practice task 3: AI system design under a customer's constraints (45 minutes)

This is what the candidate is given. It is a whiteboard round: talk for most of it. The skeleton and the tests
are what you would sketch if you had a laptop, and they are what the worked answer builds.

## The customer

Aldenmoor Mutual (fictional) is a home and motor insurer in the EU. Its claims team answers about 30,000
emails a month from policyholders ("Is a burst pipe covered?", "Where is my claim?"). Handlers spend most of
their time finding the right clause in the policy documents.

They want: **an assistant that drafts a reply to each email, with citations to the policy clauses, for a
claims handler to review and send.**

## The constraints (non-negotiable, from their security and finance teams)

1. **No public model APIs.** Policyholder emails may not be sent to a vendor's shared, internet-facing model
   service. Models must run on infrastructure Aldenmoor controls, or in a private deployment in their own
   cloud account.
2. **Data residency: EU only.** Emails, documents, indexes, logs and model inference stay in EU regions.
3. **Budget: EUR 3,000 a month,** all in: hosting, tokens and anything else that runs.
4. Handlers send every reply; nothing goes to a policyholder automatically.
5. The central log platform is shared with an outsourced IT supplier, so logs must not contain personal data.

## What we want from you

- Ask what you need to know.
- Propose a design: the components, where each runs, and how a request flows.
- Show how each constraint is enforced, and say where it is enforced in code rather than in policy.
- Cost it against the budget.
- Say what happens when something fails: the model is down, the budget is spent, or no clause matches.
- Say how you would know it works before and after launch.

## What you start from

`starter/src/interview/task3_design/`: a skeleton with the pieces named (`constraints.py`, `budget.py`,
`redact.py`, `assistant.py`, `proposal.py`). It drafts replies, but it breaks three of the five constraints
under pressure. Run:

```bash
uv run pytest -q projects/p12-interview/tests/test_p12_design.py --tree starter
```

The worked answer is `DESIGN.md` (the design document) and `WORKED_ANSWER.md` (how to talk through it).
