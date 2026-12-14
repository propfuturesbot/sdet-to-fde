# Project 1: the Helios scope pack

Part 1, "The customer". You have had the discovery call with Helios Support (read `course/p01/`). Now you
write the one-page scope, check it with a tool you build, fix what the tool finds, and send the follow-up
email.

## What you build

1. **The scope** (`starter/scope/helios-scope.md`): your first draft is there already, written straight after
   the call. Make it a scope Helios can sign: the problem in their numbers, a first version small enough to
   ship, what is out of scope, the risks, and requirements that each have an owner, a metric, a target and a
   way to test it.
2. **The scope checklist** (`testkit/scope_checklist/`): a small tool that reads a scope and asks of every
   requirement: is it testable, measurable, owned? It also flags vague words and conflicts nobody wrote down.
3. **The follow-up email** (`starter/scope/follow-up-email.md`, you create it): confirms the scope, the
   decision on any conflict, and the next steps with owners and dates.

## The scope format the checklist reads

Requirements go under a heading that contains "Requirements", as list items with indented fields:

```markdown
## Requirements

- R1: Drafted first replies for English tickets
  - Owner: a named person and their role
  - Metric: the quantity, then its unit after a comma (median first-response time, business hours)
  - Target: a comparison and a number (<= 4 hours, >= 60%, 0%, down 30%)
  - How we test: the observable check (replay, count, query, compare, audit log ...)
  - Conflicts with: R3            (optional)
  - Resolution: who decided what  (required when Conflicts with is set)
```

A Markdown table with the same column names works too.

## Run it

```bash
# the checklist on your scope (exit code 0 = passes, 1 = problems, 2 = no such file)
PYTHONPATH=testkit/scope_checklist/src uv run python -m scope_checklist projects/p01-scope/starter/scope/helios-scope.md

# the project's tests against your tree, and against the reference solution
uv run pytest -q projects/p01-scope --tree starter
uv run pytest -q projects/p01-scope

# the checklist's own unit tests
uv run pytest -q testkit/scope_checklist
```

Tests marked `catches(...)` check your scope for a kind of problem. On the starter they are expected to
fail; your job is to make them pass by fixing the scope, not the tests.

## Concepts in this project

**Separate parsing from judging.** The parser turns Markdown into `Requirement` dataclasses; the rules only
read those. A new input format never touches a rule, and a new rule never parses Markdown.
`requirements = parse_file(args.scope)` then `findings = run_checklist(requirements)` (`__main__.py`).

**A single-pass parser (a small state machine).** The parser reads each line once and keeps two pieces of
state: are we inside the Requirements section, and which requirement is open. No backtracking, so it is
O(lines). `if section_level and level <= section_level: section_level = 0` (`parser.py`) is the transition
out of the section.

**Strategy pattern.** Every rule has the same interface, `check(requirements) -> findings`, so the runner
treats them alike and a new rule is one class added to `DEFAULT_RULES`.
`return [finding for rule in rules for finding in rule.check(requirements)]` (`checklist.py`).

**Template method.** Rules that judge one requirement at a time inherit the loop from `RequirementRule` and
only answer "what is wrong with this one?". `if problem := self.problem(req): yield Finding(...)`
(`rules.py`).

**Tokenize, then look up in a set.** The vague-word scan splits text into word tokens with one regex
(`[a-z]+(?:-[a-z]+)*`, so "user-friendly" stays one token and "breakfast" never matches "fast"), then checks
each token against a `frozenset`. That is O(tokens) with O(1) lookups, instead of O(tokens x words) for a loop
of substring checks, and it cannot match inside a longer word.
`found = sorted({w for w in words(text) if w in VAGUE_WORDS})`.

**Group by key instead of comparing every pair.** To find hidden conflicts, requirements go into a dict keyed
by normalised metric name in one O(n) pass; only requirements sharing a metric are compared. Comparing every
pair would be O(n²). `by_metric[key].append(req)` (`rules.py`).

**Targets as intervals.** "<= 4 hours" is the range (-inf, 4], ">= 60%" is [60, inf), "0%" is [0, 0]. Two
targets conflict when their ranges do not overlap: `max(self.low, other.low) > min(self.high, other.high)`.
Relative targets ("down 30%") only conflict with the opposite direction.

**Exit codes are the contract.** People read the report; CI and tests read the exit code (0, 1, 2).
`return 1 if findings else 0`.
