#!/usr/bin/env bash
# Write the eval results Part 10 hands off: project 5's tagging, replayed from its recorded model answers.
# Free and offline (LLM_MODE=replay). Run from anywhere; writes projects/p10-handoff/data/runs/*.json.
set -euo pipefail
cd "$(dirname "$0")/../../.."

GOLDEN=projects/p05-classify/data/golden.jsonl
OUT=projects/p10-handoff/data/runs
LABELS=login,sso,billing,refund,integration,bug,data,howto
mkdir -p "$OUT"

run() {  # run <tree> <task> <name>
  PYTHONPATH="projects/p05-classify/$1/src" LLM_MODE=replay uv run python -m eval_runner run "$GOLDEN" \
    --task "ticket_ai.evaluate:$2" --scorer exact --scorer in_set --labels "$LABELS" \
    --name "$3" --out "$OUT/$3.json" > /dev/null
  echo "wrote $OUT/$3.json"
}

run solution small small
run solution strong strong
run solution routed routed
# The first prompt (project 5's starter): the large model obeyed "label non-English tickets 'other'" and on
# four tickets argued with itself until the call timed out, so no answer was recorded for them.
run starter strong first-prompt-strong
