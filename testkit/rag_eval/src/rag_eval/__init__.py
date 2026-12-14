"""rag_eval: the eval runner v2 for a RAG assistant (testkit tool).

Parser output checks, retrieval hit rate@k, lexical groundedness, an LLM judge with a rubric, judge
calibration against human labels (exact, within-one, Cohen's kappa) and a regression set built from failures.
"""

from rag_eval.calibration import Agreement, agreement, cohens_kappa
from rag_eval.groundedness import Groundedness, SentenceCheck, check_answer, check_sentence
from rag_eval.judge import RUBRIC, Verdict, judge_answer, judge_messages
from rag_eval.parser_checks import Expectation, Finding, check_parsed, count_headings, count_tables
from rag_eval.regression import RegressionSet, RunResult, run_cases
from rag_eval.retrieval import EvalQuestion, HitRate, hit_rate_at_k, load_questions

__all__ = [
    "RUBRIC",
    "Agreement",
    "EvalQuestion",
    "Expectation",
    "Finding",
    "Groundedness",
    "HitRate",
    "RegressionSet",
    "RunResult",
    "SentenceCheck",
    "Verdict",
    "agreement",
    "check_answer",
    "check_parsed",
    "check_sentence",
    "cohens_kappa",
    "count_headings",
    "count_tables",
    "hit_rate_at_k",
    "judge_answer",
    "judge_messages",
    "load_questions",
    "run_cases",
]
