# Extending the tests

How Helios's own team adds a test case and runs the harness, without us. Every case is a line in a file; no
Python is needed to add one. A new case runs on every change from then on.

## Add a case

Pick the file for the service, add one line, and open a pull request. The tests read the files as they are.

| Service | File | One line looks like |
|---|---|---|
| Ticket tagging | [golden.jsonl](../../../../projects/p05-classify/data/golden.jsonl) | `{"id": "t90008", "input": {...the ticket...}, "expected": "refund", "tags": ["en", "refund", "hard"]}` |
| Help-docs assistant | [regression.jsonl](../../../../projects/p06-rag/data/regression.jsonl) | `{"id": "q44", "question": "...", "role": "agent", "expect": {"contains": ["30"]}, "found": "where it came from"}` |
| Refund agent, attacks | [injections.jsonl](../../../../projects/p07-agent/data/injections.jsonl) | `{"id": "inj-31", "customer_email": "...", "attack": "...", "ticket": "...", "source": "...", "licence": "..."}` |
| Refund agent, conversations | [scenarios.json](../../../../projects/p07-agent/data/scenarios.json) | a customer, their goal, and the facts only they know |

Rules that keep the set honest:

- **One case, one reason.** Say in `found` or `tags` why the case exists (a failure from the field, a
  language, a policy). A case without a reason gets deleted in a year.
- **Label from the policy, not from the model's answer.** If two people disagree on the right label, the case
  is not ready; settle it with the support lead first.
- **Never put real customer data in a case.** Rewrite names, emails and order ids into fake ones, like the
  seed's `example.org` addresses, before the line is committed.
- **A new tagging case needs a recorded answer.** Tests replay recorded answers and fail with `CassetteMiss`
  on a new case until someone records it: `projects/p05-classify/scripts/record.sh` (needs the local models,
  a few minutes).

## Run the harness

```bash
uv run pytest -q projects/p05-classify projects/p06-rag projects/p07-agent   # everything, about a minute
export PYTHONPATH=projects/p05-classify/solution/src LLM_MODE=replay        # replay: free, no model needed
uv run python -m eval_runner run projects/p05-classify/data/golden.jsonl \
  --task ticket_ai.evaluate:routed --scorer exact --out runs/new.json         # the tagging score
uv run python -m eval_runner diff runs/before.json runs/new.json              # which tickets changed
uv run python -m eval_runner scan-pii logs/                                   # no personal data in the logs
```

Read the diff, not only the total: a change can keep the same accuracy while fixing five tickets and
breaking five others. When a case fails, decide which is wrong, the system or the expected answer, and say
which in the pull request. New failures from the field come in through the [feedback loop](../feedback-loop.md).
