"""Record what the tests replay: embeddings, answers and judge verdicts, from the real local models.

Needs Ollama with qwen3:4b and nomic-embed-text (`make model`). From the repository root:

    uv run python projects/p06-rag/scripts/record.py answers   # both trees: embeddings + answer cassette
    uv run python projects/p06-rag/scripts/record.py judge     # judge: the 30 human-labelled answers

Recording only adds what is missing (llmkit's "auto" mode), so rerunning is cheap. After changing a prompt,
rerun it: replay fails loudly on the new prompt until you do. Tests never call this; they only replay.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
DATA = PROJECT / "data"
QUESTIONS = Path(__file__).resolve().parents[3] / "helios/src/helios/help_centre/eval_questions.json"
# Asked on top of the eval set: one question per role for the permission tests, and an off-topic one.
EXTRA = [
    ("x01", "When may I approve a goodwill refund?", "agent"),
    ("x02", "When may I approve a goodwill refund?", "customer"),
    ("x03", "What is the weather in Paris tomorrow?", "agent"),
]
# The starter is recorded only for what its tests ask (chat page, regression set, conflicts, unanswerables).
STARTER_IDS = {"q01", "q29", "q33", "q34", "q35", "q36", "q37", "q38", "q39", "q40", "q41", "q42", "q43"}


def questions_for(tree: str) -> list[tuple[str, str, str]]:
    asked = [(q["id"], q["question"], "agent") for q in json.loads(QUESTIONS.read_text())] + EXTRA
    return asked if tree == "solution" else [q for q in asked if q[0] in STARTER_IDS or q[0].startswith("x")]


def record_answers(tree: str) -> None:
    """Runs inside a child process whose PYTHONPATH holds one tree. Writes data/answers-<tree>.json: every
    answer with the text of each source it cites, which is what the eval gates and the human labels read."""
    from helios_rag.assistant import build_assistant
    from helios_rag.embeddings import CachedEmbedder

    assistant = build_assistant()
    out = []
    for qid, question, role in questions_for(tree):
        answer = assistant.ask(question, role)
        print(f"{tree} {qid} refused={answer.refused} {answer.text[:90]!r}", flush=True)
        cited = [{"n": n, "slug": c.doc_slug, "text": c.text} for n, c in answer.cited_sources]
        out.append(
            {
                "id": qid,
                "role": role,
                "question": question,
                "answer": answer.text,
                "refused": answer.refused,
                "cited": cited,
            }
        )
        if isinstance(assistant.kb.embedder, CachedEmbedder):
            assistant.kb.embedder.save()  # the question vectors, so replay can embed the questions too
    (DATA / f"answers-{tree}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n")


def record_judge() -> None:
    from rag_eval import judge_answer

    from llmkit import OpenAICompatibleClient, ReplayClient

    client = ReplayClient(
        DATA / "cassettes" / "judge.jsonl",
        OpenAICompatibleClient("http://localhost:11434/v1", "qwen3:4b"),
        "auto",
    )
    labelled = [json.loads(line) for line in (DATA / "human_labels.jsonl").read_text().splitlines() if line]
    for case in labelled:
        question, ref, answer = case["question"], case["reference"], case["answer"]
        verdict = judge_answer(client, question, ref, answer)
        print(verdict.score, question[:60], flush=True)


def main() -> None:
    step = sys.argv[1] if len(sys.argv) > 1 else "answers"
    if step == "answers-in-tree":
        record_answers(sys.argv[2])
    elif step == "answers":
        for tree in ("solution", "starter"):
            env = {**os.environ, "PYTHONPATH": str(PROJECT / tree / "src"), "LLM_MODE": "auto"}
            subprocess.run([sys.executable, __file__, "answers-in-tree", tree], env=env, check=True)
    elif step == "judge":
        record_judge()
    else:
        raise SystemExit(f"unknown step {step!r}: use answers or judge")


if __name__ == "__main__":
    main()
