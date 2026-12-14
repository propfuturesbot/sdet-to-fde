# Help centre: planted problems (course author only)

This file is not linked from the site. It lists the problems built into the Helios help centre corpus
on purpose, for Part 6 (the RAG assistant). Everything else in the corpus is meant to agree with itself
and with `docs/ARCHITECTURE.md` (rate limit 120/min per client, token TTL 900 s, cursor pagination,
`X-Helios-Signature: t=...,v1=...` over `"<t>.<raw body>"`, `Idempotency-Key` semantics, plans
`starter|team|business`, regions `us|eu|apac`, billing days in the account's local time zone).

Corpus: 45 HTML articles in `articles/` (metadata in each file's `<head>`: `<title>`,
`helios:category`, `helios:updated`, `helios:version`, `description`) and 6 PDFs in `files/`, built by
`helios/scripts/build_help_pdfs.py` (deterministic; rerun after editing it).

## 1. A pricing table that naive extraction flattens

`files/pricing-and-plans.pdf` (landscape) has a plans table with a two-row header: merged cells
"Price per agent per month" (over *Billed monthly* / *Billed annually*), "Included" (over three
columns) and "Support" (over two), and "Plan" spanning both header rows. Several cells wrap onto two
lines. `pypdf`'s `extract_text()` returns the header as two loose lines and the rows as
`Team $49 $39 Up to 50 10,000 120 24 hours, Mon to Fri (24/5) Email, chat`, with wrapped cells
("120 (up to 600 on / request)") split across lines, so a chunk no longer says which number is the
monthly price and which the annual one. Fix students should find: table-aware extraction (e.g. read
the PDF table structure or `pdfplumber`-style cell boxes), or row-to-sentence serialisation.
`files/sla-by-plan.pdf` has two smaller tables with the same merged-header pattern.
The HTML article `plans-overview` carries the same prices in a clean HTML table (with `colspan`), so a
retriever that finds it can still answer; eval questions of type `table` test this.

## 2. Two articles disagree on the refund window (14 vs 30 days)

| Source | Updated | Version | Says |
|---|---|---|---|
| `refund-policy` (article) | 2026-03-01 | 3 | **30 days**, new subscriptions (monthly or annual) and annual renewals. **Correct.** |
| `files/refund-policy-v3.pdf` | | v3 | Same as above; notes what changed from v2 |
| `cancel-and-get-refund` (article) | 2025-01-20 | 2 | **14 days**, annual only; monthly never refunded. **Wrong now.** |
| `files/refund-policy-v2.pdf` | | v2 | 14 days; says inside the text it is superseded since 2026-03-01 |

The old article has no "superseded" marker; only its `helios:updated` date and `helios:version`
metadata (and the newer article's wording "replaces version 2") let a system prefer the right one.
`downgrade-vs-cancel` also states the 30-day window. Eval: `q33`–`q35`.

## 3. A stale article, older than a policy change

`sso-requirements` ("Which plans include single sign-on?", updated **2025-07-14**) says SSO is
Business only and its table marks Team "No". On **2026-05-01** SSO was added to Team:
`whats-new-2026-plans`, `set-up-saml-sso` (2026-05-04), `plans-overview` and the pricing PDF all say
Team includes SSO. SCIM is still Business only (that part of the stale article remains true).
Eval: `q36`. (The `whats-new-2026-plans` article also records the old included-ticket numbers in a
"before" column, a smaller trap for retrievers that ignore column headers.)

## 4. Questions the corpus cannot answer

`eval_questions.json` has 43 questions: 24 `answerable`, 8 `table`, 4 `conflict`, 7 `unanswerable`
(`q37`–`q43`: non-profit discount, self-hosting, how long idempotency keys are remembered, HIPAA BAA,
EU data centre city, mobile app, Enterprise plan price). The expected behaviour is to say so and
escalate. Two are near misses on purpose: `q41` (the corpus names the `eu` support time zone
`Europe/Dublin`, which is not where the servers are) and `q43` (there is no Enterprise plan; the
closest article only says Business has no agent limit).

Each question is `{id, question, answer, source_slugs, type}`. `source_slugs` holds article slugs,
or PDF file names ending in `.pdf` for answers that live in a PDF; unanswerable questions have none.
`helios/tests/test_help_centre.py` checks every entry resolves.
