"""The chat page. Run from projects/p06-rag (so Streamlit finds .streamlit/config.toml):

    PYTHONPATH=solution/src uv run streamlit run solution/src/helios_rag/app.py

Streamlit re-runs this whole script on every interaction, so state lives in `st.session_state` (the chat
history) and the expensive part, building the index, is cached once per process with `st.cache_resource`.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import streamlit as st

from helios_rag.answer import Answer
from helios_rag.assistant import DATA, Assistant, Settings, build_assistant

ROLES = {"agent": "Support agent", "customer": "Customer"}


@st.cache_resource
def get_assistant() -> Assistant:
    return build_assistant()


def feedback_file() -> Path:
    return Path(os.environ.get("P06_FEEDBACK_FILE", DATA / "feedback.jsonl"))


def as_turn(question: str, role: str, answer: Answer, helios_url: str) -> dict[str, Any]:
    sources = [
        {"n": n, "title": c.title, "section": c.section, "url": f"{helios_url}{c.url}" if c.url else None}
        for n, c in answer.cited_sources
    ]
    return {
        "question": question,
        "role": role,
        "answer": answer.text,
        "refused": answer.refused,
        "sources": sources,
    }


def save_feedback(turn: dict[str, Any], key: str) -> None:
    """One JSON line per click: what was asked, what was answered and the rating, for the regression set."""
    rating = {0: "down", 1: "up"}.get(st.session_state[key])
    if rating is None:
        return
    record = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "rating": rating, **turn}
    path = feedback_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def show_turn(i: int, turn: dict[str, Any]) -> None:
    st.chat_message("user").write(turn["question"])
    with st.chat_message("assistant"):
        st.markdown(turn["answer"])
        if turn["sources"]:
            lines = []
            for s in turn["sources"]:
                name = f"{s['title']}: {s['section']}" if s["section"] else s["title"]
                lines.append(
                    f"[{s['n']}] [{name}]({s['url']})" if s["url"] else f"[{s['n']}] {name} (internal)"
                )
            st.caption("Sources  \n" + "  \n".join(lines))
        key = f"feedback-{i}"
        st.feedback("thumbs", key=key, on_change=save_feedback, args=(turn, key))


def main() -> None:
    st.set_page_config(page_title="Helios help assistant")
    st.title("Helios help assistant")
    st.caption(
        "Answers from the Helios help centre, with the sources they came from. "
        "When the help centre does not say, it tells you so."
    )
    role = st.sidebar.radio("Asking as", list(ROLES), format_func=ROLES.__getitem__)
    turns: list[dict[str, Any]] = st.session_state.setdefault("turns", [])
    for i, turn in enumerate(turns):
        show_turn(i, turn)
    if question := st.chat_input("Ask a question about Helios"):
        with st.spinner("Searching the help centre"):
            answer = get_assistant().ask(question, role)
        turn = as_turn(question, role, answer, Settings.from_env().helios_url)
        turns.append(turn)
        show_turn(len(turns) - 1, turn)


main()
