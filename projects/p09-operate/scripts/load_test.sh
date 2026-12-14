#!/usr/bin/env bash
# A real load run: start the assistant on 127.0.0.1 with a stand-in model, stream drafts from 20 users for
# 15 s with Locust, then fail (exit 1) if a threshold is broken. TREE=starter to load-test your starter.
set -euo pipefail
cd "$(dirname "$0")/../../.."
tree=${TREE:-solution}
port=${PORT:-8109}
out=${OUT:-runs/load}
mkdir -p "$(dirname "$out")"
PYTHONPATH="projects/p09-operate/$tree/src" uv run python -m helios_ops serve --port "$port" &
server=$!
trap 'pkill -P $server; kill $server' EXIT   # uv run starts python as a child
for _ in $(seq 50); do curl -fsS "http://127.0.0.1:$port/healthz" >/dev/null 2>&1 && break; sleep 0.2; done
uv run locust -f projects/p09-operate/load/locustfile.py --host "http://127.0.0.1:$port" \
  --headless -u 20 -r 20 -t 15s --csv "$out" --only-summary || true   # the thresholds decide, not Locust
uv run python -m ops_check load-check "${out}_stats.csv" -t 'TTFT:p95<=1500' -t 'stream total:p95<=3000' \
  -t 'Aggregated:failure_rate<=0.01'
