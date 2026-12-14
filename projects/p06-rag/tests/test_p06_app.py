"""The chat page in a real browser: ask, see an answer with a source link, give feedback.

Starts the Streamlit app in replay mode on a free port. Marked `browser`; skipped when Playwright's Chromium
is not installed (`uv run playwright install chromium`).
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

PROJECT = Path(__file__).resolve().parents[1]
QUESTION = "How long is a Helios API access token valid?"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def wait_until_healthy(url: str, process: subprocess.Popen[bytes], timeout: float = 60) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"streamlit exited with {process.returncode}")
        try:
            with urllib.request.urlopen(f"{url}/_stcore/health", timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.2)
    raise TimeoutError(f"{url} did not become healthy")


@pytest.fixture(scope="module")
def browser() -> Iterator[object]:
    with sync_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except sync_api.Error as exc:
            pytest.skip(f"Chromium is not installed for Playwright: {exc}")
        yield browser
        browser.close()


@pytest.fixture(scope="module")
def chat_app(browser: object, tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[str, Path]]:
    tree = os.environ.get("SDET_TREE", "solution")
    feedback = tmp_path_factory.mktemp("feedback") / "feedback.jsonl"
    port = free_port()
    env = {
        **os.environ,
        "PYTHONPATH": str(PROJECT / tree / "src"),
        "LLM_MODE": "replay",
        "P06_FEEDBACK_FILE": str(feedback),
    }
    app = PROJECT / tree / "src" / "helios_rag" / "app.py"
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(app),
        "--server.port",
        str(port),
        "--server.headless",
        "true",
        "--browser.gatherUsageStats",
        "false",
    ]
    process = subprocess.Popen(
        command, cwd=PROJECT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
    )
    url = f"http://127.0.0.1:{port}"
    try:
        wait_until_healthy(url, process)
        yield url, feedback
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.mark.browser
def test_p06_chat_answers_with_a_source_link_and_takes_feedback(browser, chat_app) -> None:
    url, feedback = chat_app
    page = browser.new_page()
    page.goto(url)
    page.get_by_placeholder("Ask a question about Helios").fill(QUESTION)
    page.keyboard.press("Enter")
    answer = page.get_by_test_id("stChatMessage").nth(1)
    sync_api.expect(answer).to_contain_text("900 seconds", timeout=60_000)
    link = answer.get_by_role("link").first
    sync_api.expect(link).to_have_attribute("href", "http://localhost:8000/help/api-getting-started")
    answer.get_by_role("radio", name="Thumbs up").click()
    deadline = time.monotonic() + 10
    while not feedback.exists() and time.monotonic() < deadline:
        time.sleep(0.2)
    (record,) = [json.loads(line) for line in feedback.read_text().splitlines()]
    assert (record["question"], record["rating"]) == (QUESTION, "up")
    page.close()
