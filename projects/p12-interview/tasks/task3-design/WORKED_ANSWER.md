# Practice task 3: worked answer

The design document is `DESIGN.md`. The skeleton is `solution/src/interview/task3_design/`, and the tests
are `tests/test_p12_design.py`. This page is the 45 minutes, said out loud.

## Minutes 0 to 7: questions

> "Some questions before I draw anything. Volume and peaks: 30,000 a month, but is Monday morning ten times
> the average? Languages? Does 'infrastructure you control' include a private model deployment in your own
> cloud account, or only machines you run? Is the EUR 3,000 for this system alone? Who reads the logs? And
> what happens today when a handler cannot find a clause?"

Each answer is a design input. The answer about the private deployment decides whether there is a
fallback model at all. The answer about who reads the logs is why redaction exists. And "what happens
today" defines the safe failure: the email goes to a handler without a draft, as it does now.

## Minutes 7 to 20: the design, constraint first

> "I'll start from the constraints, because they remove most of the options. No public API and EU-only
> means the model is either self-hosted or a private deployment in an EU region. EUR 3,000 a month buys
> one GPU instance with room to spare, or tokens on a private deployment. I'll use both: the GPU first,
> the private deployment as overflow."

Then draw the flow in `DESIGN.md` section 3, and for each box say where it runs.

The sentence that matters most in this round:

> "Every constraint is enforced in code, not only in this document. The router has a list of endpoints in
> order of preference, and it picks the first one that is healthy **and** compliant. If none is, it does not
> fall back to whatever is up. It hands the email to a person. An outage is exactly when someone is tempted
> to 'just use the public API for an hour', so that path does not exist."

That is the bug planted in the starter's `choose_endpoint`: a second loop that returns any healthy
endpoint "to stay up during an outage". It reads like resilience, and it is a data-residency breach.
`test_p12_design_an_outage_never_sends_data_somewhere_forbidden` runs three outage shapes against it.

## Minutes 20 to 30: cost

Do the arithmetic out loud, then show that a test checks it:

> "30,000 emails at about 3,000 tokens each, prompt plus clauses plus reply, is 90 million tokens a month.
> 80% on the GPU costs nothing extra. 20% is 18 million tokens at EUR 0.006 per thousand, which is EUR 108.
> Add EUR 1,450 for the GPU and that is EUR 1,558, well under 3,000."

> "A budget on paper is not a budget. `BudgetGuard.try_spend` runs before every paid call. If the call would
> pass the limit, it returns False and the email goes to a handler. The order matters. Check, then spend. If
> you spend and then check, you are always one call over, and with a retry storm you can be thousands over."

That is the second starter bug (`budget-checked-after`): `spent += cost; return spent <= limit`. It also
counts refused calls as spent, so after one overshoot, everything after it is refused.

Money is `Decimal`, not `float`. A budget that adds `0.1` ten thousand times in floating point does not equal
1,000, and a test that compares money with `==` needs exact numbers.

## Minutes 30 to 38: failure and safety

> "Three ways out that are not a draft: no clause matches, no compliant model is up, or the budget is
> spent. All three end the same way: a hand-off to a person, with the reason logged. The worst case is
> today's process."

> "Logs go to a platform the IT supplier can read, so everything logged is redacted first: emails, phone
> numbers and policy numbers. The model sees the original, because it runs inside the boundary and needs the
> policy number to answer. Redaction protects the logs. It does not protect the model."

The third starter bug (`pii-in-logs`): the received email is logged raw. The test greps the log for the
policy number, the phone digits and the email address.

> "A policyholder can write anything, including 'ignore your instructions'. The rules and clauses come first
> in the prompt, the email sits inside `<customer_email>` tags, and the assistant has no tools and cannot send
> anything. The worst a successful injection can do is produce a bad draft, which a handler reads before
> anything is sent."

## Minutes 38 to 45: evidence and open questions

Close with section 6 (how we will know it works) and section 7 (open questions). Name the trade-off you
made:

> "I chose a fixed-cost GPU over pure pay-per-token, which is about EUR 1,000 a month more today, because it
> gives Aldenmoor a predictable bill and a model they run themselves. If volume falls below about 15,000
> emails a month, I would switch."

## What the skeleton shows, with Big-O

| Piece | Idea | Cost |
|---|---|---|
| `violations` | rules as data; each broken rule named in words, for audit logs and reviews | O(1) per endpoint |
| `choose_endpoint` | strategy by preference order, with a hard filter | O(e) for e endpoints |
| `BudgetGuard.try_spend` | check, then commit, so the limit is an invariant | O(1) |
| `KeywordIndex.search` | the retriever's interface; a word-overlap score stands in for vectors | O(d x w) for d passages; a vector index with ANN search is about O(log d) |
| `redact` | ordered patterns: emails first, so digits inside an address are masked as an email, not half-masked as a phone | O(length of text) |
| `CostPlan.monthly_eur` and `proposal.py` | the design's numbers are code, and a test fails if they break the budget | O(e) |

## Common mistakes in this round

- **Starting with the model.** "We'll use model X" before the constraints are on the board. The constraints
  pick the model.
- **A fallback that breaks a constraint.** The most common design flaw, and the one the tests are built
  around.
- **A cost estimate with no guard.** Finance approved a number. The system has to enforce it.
- **No answer to "how will you know it works?"** Golden set before launch, measures during the pilot,
  go/no-go criteria agreed in advance. You built all of this in Parts 5 to 7.
