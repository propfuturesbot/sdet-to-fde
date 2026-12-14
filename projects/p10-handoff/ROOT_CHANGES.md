# Root changes Project 10 needs

Files outside `projects/p10-handoff/` and `course/p10/` that this project's owner may not edit. Apply them
when merging.

## Already done (allowed shared edits)

- `pyproject.toml` dev dependencies, added with `uv add --dev`: `matplotlib` (the evidence chart), `pyyaml`
  (the status items file; it was already installed as a transitive dependency, now declared) and
  `types-pyyaml` (mypy stubs). `uv.lock` updated by uv.
- No testkit change: the tool imports the existing `eval_runner` package.

## To do

1. **THIRD_PARTY_NOTICES.md**: regenerate the package table, which now gains matplotlib and what it pulls in:

   ```bash
   uv run python scripts/notices.py
   ```

   New rows to expect: matplotlib 3.11.2 (Matplotlib License, PSF-based, permissive), contourpy 1.4.0
   (BSD-3-Clause), cycler 0.12.1 (BSD-3-Clause), fonttools 4.69.1 (MIT), kiwisolver 1.5.1 (BSD-3-Clause),
   pyparsing 3.3.3 (MIT), types-PyYAML (Apache-2.0). numpy, pillow and PyYAML are already listed. Three of
   them (matplotlib, cycler, kiwisolver) carry the licence text rather than an SPDX id in their metadata;
   check the generated rows read sensibly.

2. **Makefile / CI**: nothing required. `uv run pytest -q` and `uv run pytest -q projects --tree starter`
   already pick up `projects/p10-handoff/tests`. Optional, to type-check the tool in CI the way the other
   projects are checked by hand:

   ```bash
   (cd projects/p10-handoff/solution/src && uv run mypy --ignore-missing-imports handoff)
   ```

3. **docs/REUSE.md**: optional row for Part 10: matplotlib, "the evidence chart", Matplotlib License
   (PSF-based), dependency.
