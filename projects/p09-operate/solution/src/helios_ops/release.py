"""The release gate for the tagging model: a change ships only if the eval gate passes against the pinned
baseline (data/runs/routed.json, project 5's routed setup: 96.5% on 57 golden tickets).

The policy, and why:
- the mean may drop at most 5 points. Project 5's accuracy report measured about 4 points of run-to-run noise
  on this 57-case set, so a tighter mean check would block on noise;
- at most one case may go from right to wrong. Inside that noise band the mean cannot see a real regression;
  per-case flips can, because at temperature 0 the same ticket gets the same answer (99% agreement measured).
"""

from __future__ import annotations

from pathlib import Path

from eval_runner import load_run
from ops_check import GatePolicy, GateResult, gate

from helios_ops.sim import RUNS

BASELINE = RUNS / "routed.json"
RELEASE_GATE = GatePolicy(max_accuracy_drop=0.05, max_regressions=1)


def check_release(candidate: Path, baseline: Path = BASELINE) -> GateResult:
    return gate(load_run(baseline), load_run(candidate), RELEASE_GATE)
