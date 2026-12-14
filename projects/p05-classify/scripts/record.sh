#!/usr/bin/env bash
# Record the model answers the tests replay, against the real local models (Ollama), for both trees.
# Only missing answers are recorded (a changed prompt is a new request); delete tests/cassettes/*.jsonl to
# record everything again. Needs: ollama pull qwen3:1.7b && ollama pull qwen3:4b
#
#   projects/p05-classify/scripts/record.sh          (from the repository root)
set -euo pipefail
cd "$(dirname "$0")/../../.."
for tree in solution starter; do
  P05_RECORD=1 uv run pytest -q projects/p05-classify --tree "$tree" -p no:cacheprovider || true
done
uv run pytest -q projects/p05-classify && uv run pytest -q projects/p05-classify --tree starter
