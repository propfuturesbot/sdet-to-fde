# Root changes the capstone needs (not applied)

The capstone works today without any change outside `capstone/` and `course/p11/`:
`uv run pytest -q capstone` runs on its own, and a plain `uv run pytest -q` from the root collects it too
(the root `pyproject.toml` has no `testpaths`). Nothing here is required; each item makes the capstone a
first-class part of `make check`.

## New dependencies

None. Everything used is already in the workspace: FastAPI, httpx, Pydantic, uvicorn (helios), llmkit,
testkit (scope_checklist, data_checker, eval_runner, agent_sim).

## Makefile

`types` checks only `helios/src`. Add the capstone's two source trees, each from inside its folder (from the
root, mypy resolves `llmkit` to the workspace folder of that name instead of the installed package):

```make
types: ## Mypy on the Helios package and the capstone
	uv run mypy --ignore-missing-imports helios/src
	cd capstone/quillfield/src && uv run mypy --ignore-missing-imports .
	cd capstone/reference-solution/src && uv run mypy --ignore-missing-imports .
```

`test` needs nothing: the first line (`uv run pytest -q`) already runs the capstone. The capstone has no
starter tree, so the `--tree starter` line should keep pointing at `projects` only.

## ci.yml

Nothing beyond the Makefile change (CI runs `make lint`, `make types`, `make test`).

## pyproject.toml (optional)

- If you set `testpaths` at the root later, include `"capstone"`.
- Optional: make Quillfield a workspace member so `uv run python -m quillfield serve` works without
  `PYTHONPATH`. It would need a `capstone/quillfield/pyproject.toml` (hatchling, `packages =
  ["src/quillfield"]`, the same dependencies as helios minus jinja2/faker/typer) and
  `members = ["helios", "testkit", "llmkit", "capstone/quillfield"]`. Not done, to keep the capstone
  self-contained; `capstone/conftest.py` puts both source trees on `sys.path` for tests.

## THIRD_PARTY_NOTICES.md

Nothing to add: no third-party code or data was copied.

## Marker

`capstone/conftest.py` registers a `planted(name)` marker for tests that detect a problem planted in
Quillfield. It is separate from the root `catches(bug)` marker on purpose: `catches` turns into a strict
xfail under `--tree starter`, and the capstone has no starter tree.
