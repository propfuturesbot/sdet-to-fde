"""Eval runner: score a model-backed task against a golden set, repeated, with cost and latency, and compare
two runs. Plus a personal-data scanner for prompts and logs."""

from eval_runner.cost import call_cost
from eval_runner.golden import Case, load_golden
from eval_runner.results import RunDiff, diff_runs, load_run, save_run
from eval_runner.runner import CaseResult, RunResult, TaskOutput, run_eval
from eval_runner.scorers import ExactMatch, FuzzyMatch, LabelInSet, NormalisedMatch, Scorer

__all__ = [
    "Case",
    "CaseResult",
    "ExactMatch",
    "FuzzyMatch",
    "LabelInSet",
    "NormalisedMatch",
    "RunDiff",
    "RunResult",
    "Scorer",
    "TaskOutput",
    "call_cost",
    "diff_runs",
    "load_golden",
    "load_run",
    "run_eval",
    "save_run",
]
