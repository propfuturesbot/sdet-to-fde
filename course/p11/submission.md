# Submitting your capstone

## What to hand in

One folder, `submission/`, at the root of your copy of the course repository:

| Path | What | Rubric area |
|---|---|---|
| `submission/README.md` | one page: the real requirement in one sentence, what you built, your results with their numbers, how to run the tests | all |
| `submission/discovery.md` | your notes: facts with their sources (file, or transcript timestamp), the conflict, open questions with owners | 1 |
| `submission/scope.md` | the scope, in the format the scope checklist reads (requirements under a "Requirements" heading) | 2 |
| `submission/src/` | your code | 3 |
| `submission/tests/` | your tests (file names starting `test_cap_`), golden set and cassettes | 4 |
| `submission/problems.md` | each problem you found in Quillfield: evidence, effect, the test that catches it | 5 |
| `submission/deploy.md`, `submission/demo.md` | the deploy note and the demo outline | 6 |
| `submission/self-grade.md` | your grade against the rubric, area by area, with evidence | — |

## Before you submit, run

```bash
uv run python -m scope_checklist submission/scope.md     # explain any finding you keep
uv run pytest -q submission                               # offline, one command
uv run ruff check submission && uv run ruff format --check submission
```

Then turn your network off and run the tests again. If they fail, they are not replaying (gate G2).

## How to submit

Push your copy to a repository you own and send the link to your instructor, or zip `submission/` (no
`.venv`, no model files, under 5 MB) and upload it. Include the commit hash in your message.

## What happens next

An instructor grades it with the same rubric within five working days and sends back the grade sheet in
the format of `capstone/grading/sample-graded.md`. A "revise" result names the areas to revise; resubmit
only those files.
