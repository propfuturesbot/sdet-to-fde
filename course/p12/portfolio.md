# Your public portfolio and your test kit as proof (lessons 12.5 and 12.6)

An interviewer will spend about five minutes on your repository before the call. In that time they should
find three things: a problem a customer had, what you built for it, and the evidence that it works. This
page shows how to arrange the course projects so they find all three.

## Publish your own copy

1. Fork or copy this repository to your own account. It is MIT licensed. Keep the `LICENSE` file and say in
   your README that the course provided Helios and the starters. Be exact about what you built: the fixes,
   the tests you added, the reports you wrote. Interviewers check.
2. Make your commits your own. Commit as you fix each planted bug, with a message that says what was wrong
   and how you found it ("Sync ignored updates: INSERT OR IGNORE; caught by the changed-record test"). Your
   history is evidence of how you work.
3. Check it from a logged-out browser. It must be public, the README must render, and CI must be green.

## The top-level README: one screen

Replace the course README with yours. Keep it to what fits on one screen:

```markdown
# <Your name>: integration and AI engineering portfolio

Seven projects for one fictional customer, Helios Support (a help-desk company), from the first discovery
call to an AI agent in production. Each folder has the customer's problem, my solution, the tests that prove
it, and what I would do next.

| Project | Customer problem | Evidence |
|---|---|---|
| [Ticket sync](projects/p03-ticket-sync/) | "Sync our tickets into your service" | survives 10 injected API faults; idempotent; resumable |
| [Reconciliation](projects/p04-reconcile/) | "Our numbers don't match billing" | every difference explained; report for finance |
| [Refund agent](projects/p07-agent/) | "Can the assistant do refunds?" | never pays twice; 30 injection cases; human approval |
| ... | | |

How I test: [testkit/](testkit/), the tools I built to check integrations, data and LLM systems.
```

## Each project: a one-paragraph case study

Every project README already explains the code. Add a short section at the top, in this order:

> **The customer's problem.** One sentence, in their words.
> **What I built.** Two sentences.
> **The evidence.** The tests, the numbers, the report. Link the exact files.
> **What went wrong and how I found it.** One planted bug, as if it were real: the symptom, the test that
> caught it, the fix.
> **What I would do next.** Two items. This shows judgement.

## Which project proves what

Point each interview round at the folder that supports it.

| Folder | What it proves | Interview round |
|---|---|---|
| `projects/p01-scope/` and `course/p01/` | turning a vague request into a scope with owners, metrics and tests | case decomposition, behavioural |
| `projects/p02-ticket-analyzer/` | clean Python, handling messy data, golden tests; `ci-example/ci.yml` for CI | coding |
| `projects/p03-ticket-sync/` and `course/p03/integration-note.md` | APIs, pagination, rate limits, retries, webhooks, idempotency; a note written for the customer's team | integration task |
| `projects/p04-reconcile/` and `course/p04/reconciliation-report-example.md` | SQL, data reconciliation, explaining numbers to finance | SQL and data |
| `projects/p05-classify/` and `course/p05/data-handling-note.md` | LLMs on a local model, redaction before inference, measured accuracy | AI system design |
| `projects/p06-rag/` and `course/p06/go-no-go.md` | retrieval, citations, "I don't know", a go/no-go decision from evals | AI system design |
| `projects/p07-agent/` and `course/p07/risk-register.md` | tool use with human approval, idempotent payouts, prompt-injection testing | AI system design, behavioural |
| `projects/p12-interview/` | timed practice tasks with your own answers | all technical rounds |

## The test kit as proof (lesson 12.6)

Most candidates show what they built. Showing how you check it sets you apart, and it is the skill you bring
from QA. The `testkit/` folder is that proof. Present it as a set of tools, each with the question it
answers:

| Tool | The question it answers | Where it is used |
|---|---|---|
| `testkit/scope_checklist/` | is every requirement owned, measurable and testable? | project 1 |
| `testkit/mock_helpdesk/` | what does my integration do when the API is slow, rate-limited, wrong or down? | project 3 |
| `testkit/data_checker/` | does this dataset meet its contract, and has it drifted? | project 4 |
| `testkit/eval_runner/` | how accurate is the model on a golden set, what does it cost, and does any personal data leak? | project 5 |
| `testkit/rag_eval/` | is the right passage retrieved, and is the answer grounded in it? | project 6 |
| `testkit/agent_sim/` | does the agent take the right actions, in the right order, and never the forbidden ones? | project 7 |
| `testkit/deploy_check/` | is the deployment up, no wider in access than it needs, talking only to allowed hosts, and free of secrets? | project 8 |
| `testkit/ops_check/` | did quality drop since the last release, would an alert fire, and does the load test hold its thresholds? | project 9 |

The handoff tool in `projects/p10-handoff/` and your capstone in `capstone/` belong in the portfolio too:
the first shows you can turn results into a decision for people who do not read code, the second that you
can run an engagement without step-by-step help.

In the interview, pick one tool and show one test that caught something real. Three good examples:

- `projects/p03-ticket-sync/tests/test_p03_sync_mock.py`: the sync against the mock helpdesk with faults
  switched on. Say which fault would have caused an incident, and what it would have cost.
- `projects/p04-reconcile/tests/golden/` with `test_p04_golden.py`: a dataset small enough to check by hand,
  which makes the big numbers believable.
- `projects/p07-agent/tests/test_p07_injections.py`: 30 prompt-injection cases, run against the recorded
  model. "The structural check fails for all 30 on the broken version" is a sentence an interviewer remembers.

## What not to do

- Do not present the solution trees as your own work. Your work is your fixes, your tests and your write-ups.
- Do not link to a repository with a red CI badge.
- Do not put secrets, real customer data or an employer's code in it, even briefly. Git keeps history.
