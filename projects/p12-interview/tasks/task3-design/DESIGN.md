# Design: claims-email drafting assistant for Aldenmoor Mutual

Status: proposal for review. Author: forward deployed engineer. Reviewers: Aldenmoor claims operations,
security, finance.

## 1. Problem and goal

Claims handlers answer about 30,000 policyholder emails a month. Most of the time goes on finding the
clause that answers the question. Goal: a drafted reply, with clause citations, waiting in the handler's
queue when they open the email. The handler edits and sends it.

**Success measures** (agreed before the pilot, measured on a 500-email golden set and in production):

| Measure | Target | How we measure |
|---|---|---|
| Drafts a handler sends with light or no edits | 60% or more | handler marks "used as is / light edit / rewrote" in the queue |
| Drafts that cite a clause that does not support the answer | under 2% | weekly sample of 100, reviewed by a senior handler |
| Median handling time per email | down 30% | queue timestamps, before and after the pilot |
| Personal data in logs | 0 occurrences | the redaction test in CI, plus a daily scan of a log sample |

**Out of scope for version 1:** sending replies automatically, reading attachments (photos, PDFs from
policyholders), languages other than English and German, and claim decisions of any kind.

## 2. Constraints and where each one is enforced

| Constraint | Enforced by | In code |
|---|---|---|
| No public model APIs | the endpoint registry lists only private endpoints; the router refuses any endpoint marked `public_api`, even during an outage; network egress rules allow only the two model hosts | `constraints.violations`, `choose_endpoint` |
| EU residency | every component is deployed in `eu-central` or `eu-west`; the router refuses any other region | same; plus the infrastructure policy that blocks other regions in the cloud account |
| EUR 3,000 a month | the cost plan below; a spending guard checked **before** each paid call; a hand-off when it is spent | `CostPlan.monthly_eur`, `BudgetGuard.try_spend` |
| A person sends every reply | the assistant has no send function; it writes to the handler's draft queue only | `Draft` has no recipient field |
| No personal data in logs | logs pass through `redact` (emails, phone numbers, policy numbers); the model sees the original, because it runs inside the boundary | `redact.redact`, `DraftingAssistant.draft` |

The tests in `tests/test_p12_design.py` check each row. A constraint that only exists in a document gets
broken in the first outage, and the "outage" tests are there to make sure it does not.

## 3. Design

```text
 email arrives ─► queue (EU) ─► drafting worker (EU, Aldenmoor's cloud account)
                                   │ 1. log the received email, redacted
                                   │ 2. retrieve top 3 clauses ─► vector index (EU, private)
                                   │ 3. choose a model endpoint: healthy and compliant, or hand off
                                   │ 4. reserve the cost in the budget guard, or hand off
                                   │ 5. draft with citations ─► self-hosted 8B model (eu-central, GPU)
                                   │                          └► overflow: private deployment (eu-west)
                                   ▼
                          handler's draft queue ─► handler edits and sends
```

- **Retrieval.** About 40 policy documents in 2 languages are split by clause. The clause is the unit a
  handler cites, so it is the chunk. The documents are embedded with a small open embedding model on the
  same GPU and stored in a vector index in the EU. Each draft gets the top three clauses. Below a similarity
  threshold, there is no draft: "no policy passage matches" goes to a person. (The skeleton uses a keyword
  index with the same interface.)
- **Generation.** First choice: an 8B open-weights model on one GPU instance in `eu-central`. It handles about
  80% of volume. Overflow and the fallback during maintenance: a private, single-tenant deployment of a
  managed model in Aldenmoor's own cloud account in `eu-west`. It is pay-per-token, never internet-facing,
  and covered by their existing data processing agreement. The prompt puts rules and clauses first and the
  email inside `<customer_email>` tags, so text in an email is treated as data.
- **Failure.** Every failure path ends in the handler's normal queue with no draft and a reason. The
  handler does the work as they do today. No failure path sends data somewhere it may not go.

## 4. Cost (monthly, illustrative prices)

| Item | Basis | EUR / month |
|---|---|---|
| GPU instance for the 8B model and embeddings, `eu-central`, reserved | fixed | 1,450 |
| Private deployment, `eu-west`, 20% of 30,000 emails x 3,000 tokens = 18M tokens at EUR 0.006 / 1k | variable | 108 |
| **Plan total** | `PLAN.monthly_eur()`, checked by a test | **1,558** |
| Headroom under EUR 3,000 | queue, index, storage and logs (about EUR 150) fit here | 1,442 |

The spending guard on the variable part is set to `(3,000 - fixed) x 0.8 = EUR 1,240` a month
(`VARIABLE_BUDGET_EUR`). That is more than ten times the planned token spend, and it keeps 20% back. If
volume triples, or the self-hosted model is down for a week, spend stops at the guard and emails go to
handlers undrafted. The bill does not grow past what finance approved.

**Alternative considered:** only the pay-per-token private deployment, with no GPU. That costs about EUR 540
at today's volume, which is cheaper. We prefer the GPU because the price per token is the vendor's to change
and the fixed cost is ours. We would revisit this if volume stays under 15,000 emails a month.

## 5. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A draft cites the wrong clause and the handler trusts it | medium | high | citations link to the clause text; weekly sampled review; the golden set is run in CI on every prompt or model change |
| An email contains instructions ("ignore your rules ...") | medium | low (no tools, no sending) | the email is data inside tags; the model has no actions to misuse |
| Self-hosted GPU outage | low | medium | overflow endpoint; then hand-off; drafting is a convenience, not a dependency |
| Redaction misses a format (an IBAN, a vehicle registration) | medium | high (supplier sees it) | add patterns with tests; scan a log sample daily; the tests are the list of what we promise |
| Volume grows past the GPU's capacity | medium | low | overflow absorbs it; the budget guard caps it; revisit sizing monthly |

## 6. How we will know it works

- **Before launch:** a 500-email golden set with the right clauses, labelled by two senior handlers. We
  measure retrieval (is the right clause in the top 3?) and groundedness (does the draft follow from the
  cited clauses?) with the eval tools from Parts 5 and 6. The constraint tests run in CI.
- **During the pilot (one team, four weeks):** the handler ratings, handling time, the fallback and hand-off
  counts, and spend against the guard, on one dashboard.
- **Go / no-go:** the success measures in section 1, reviewed with claims operations at week four.

## 7. Open questions for Aldenmoor

1. Is the private deployment in `eu-west` acceptable to security as "infrastructure Aldenmoor controls"? If
   not, we size the GPU for 100% of volume (about EUR 2,900 for two instances), which is close to the budget.
2. How long may drafts and logs be kept? We propose 30 days for drafts and 90 for redacted logs.
3. German emails: is the same clause wording used in the German policy documents, so citations line up?
