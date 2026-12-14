#!/usr/bin/env bash
# Record the model answers the capstone tests replay, against local models (Ollama), then replay them.
# Only missing answers are recorded (a changed prompt is a new request); delete data/cassettes/*.jsonl to
# record everything again. Needs: ollama pull qwen3:1.7b && ollama pull qwen3:4b
#
#   capstone/reference-solution/scripts/record.sh          (from the repository root)
set -euo pipefail
cd "$(dirname "$0")/../../.."
CAPSTONE_RECORD=1 uv run pytest -q capstone/reference-solution/tests/test_p11_eval.py -p no:cacheprovider -s || true
uv run pytest -q capstone
