#!/usr/bin/env bash
# Rebuild data/runs/ (the eval gate's inputs) from project 5's recorded answers. Replay only: no model needed.
set -euo pipefail
cd "$(dirname "$0")/../../.."
export PYTHONPATH=projects/p05-classify/solution/src LLM_MODE=replay
golden=projects/p05-classify/data/golden.jsonl
labels=login,sso,billing,refund,integration,bug,data,howto
for task in routed small strong; do
  uv run python -m eval_runner run "$golden" --task "ticket_ai.evaluate:$task" --scorer exact --scorer in_set \
    --labels "$labels" --name "$task" --out "projects/p09-operate/data/runs/$task.json"
done
