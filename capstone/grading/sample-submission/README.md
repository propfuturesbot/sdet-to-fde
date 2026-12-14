# Capstone submission: Quillfield Freight

*Sample learner submission, used in lesson 11.7. Written to be realistic: it has real strengths and real
gaps. The graded version is `../sample-graded.md`.*

## Summary

Quillfield asked for a tracking chatbot. After the kick-off call I think the bigger problem is exception
emails that sit in exceptions@ for hours, so I built an **exception reader**: it reads each email with a
local model, finds the shipment and records the exception in the TMS. Weather delays are recorded and sent
to the customer automatically, because they are low risk and Renata wants customers told straight away;
every other code waits for a dispatcher to approve.

I also found four problems in the TMS.

## Files

| File | What |
|---|---|
| `discovery.md` | my notes from the materials and the call |
| `scope.md` | the scope |
| `build-and-tests.md` | what I built, how it works, the tests and the eval |
| `bugs.md` | the TMS problems I found |
| `deploy-and-demo.md` | deploy note and demo plan |

## How to run

```bash
uv run pytest -q submission/tests          # 23 tests, model answers replayed from cassettes
```

## Results

- Code accuracy **90%** on my golden set of 10 emails (qwen3:4b, replayed; `golden.jsonl`, `run.json`).
- Weather delays go out in under a minute instead of hours.
