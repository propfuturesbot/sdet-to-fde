#!/usr/bin/env bash
# Build the generated parts of the Helios handoff package (course/p10/handoff/) and check the whole package:
# the evidence chart and page from project 5's results, the index, then every link and required section.
# Exits 1 if the package is incomplete. Run make_runs.sh first to refresh the results files.
set -euo pipefail
cd "$(dirname "$0")/../../.."

RUNS=projects/p10-handoff/data/runs
PYTHONPATH=projects/p10-handoff/solution/src uv run python -m handoff build course/p10/handoff \
  --title "Helios handoff package" \
  --run "Small model alone=$RUNS/small.json" \
  --run "Large model alone=$RUNS/strong.json" \
  --run "Routed (recommended)=$RUNS/routed.json" \
  --focus "Routed (recommended)" \
  --source "Ticket tagging, project 5 golden set: 57 tickets, recorded answers of qwen3:1.7b and qwen3:4b."
