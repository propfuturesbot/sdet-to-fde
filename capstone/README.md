# Capstone (Part 11): Quillfield Freight

A second customer, in another industry, with no step-by-step instructions: the learner runs a whole
engagement on their own and grades it with a rubric.

| Path | What it is | Who reads it |
|---|---|---|
| `quillfield/` | the customer: a regional LTL freight carrier. Its TMS API (FastAPI, in memory, seeded), the brief, the kick-off transcript, the written materials and an exceptions@ mailbox export | learners |
| `quillfield/PLANTED.md` | the planted problems, the mailbox traps, the hidden requirement and the conflict | instructors only |
| `grading/` | the rubric, a sample submission, and that submission graded honestly | learners (lessons 11.6-11.7) |
| `reference-solution/` | a complete reference engagement: discovery notes, scope, the exception desk (build), the harness, the planted problems found, deploy note, demo outline | after submission (lessons 11.9-11.12) |
| `../course/p11/` | the learner brief, submission instructions, instructor notes, walkthrough notes for 11.9-11.12 | |

```bash
uv run pytest -q capstone                                          # everything, offline, a few seconds
PYTHONPATH=capstone/quillfield/src uv run python -m quillfield serve   # the TMS on 127.0.0.1:8100
```

`conftest.py` puts `quillfield/src` and `reference-solution/src` on `sys.path`, so neither needs installing.
Changes the root files would need to include the capstone in `make check` are in `ROOT_CHANGES.md`.
