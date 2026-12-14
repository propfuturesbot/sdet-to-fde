"""Load-test thresholds that fail the build (lessons 9.9-9.11).

The thresholds are checked on stats files from real Locust runs (data/locust/): 20 users streaming drafts
for 15 s from a stand-in model with a 0.3 s time to first token. `solution_stats.csv` is the solution;
`starter_stats.csv` is the starter, where the spend guard holds its lock for the whole stream, so the streams
queue behind one another and time to first token grows with the queue.

The real run (`test_a_real_load_run_meets_the_thresholds`) starts the server and Locust in subprocesses on
127.0.0.1 and takes about 20 s, so it runs only with P09_LOAD=1.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import helios_ops
import httpx
import pytest
from ops_check import Threshold, check, read_stats
from ops_check.cli import app
from typer.testing import CliRunner

PROJECT = Path(__file__).resolve().parents[1]
RECORDED = PROJECT / "data" / "locust"
THRESHOLDS = ["TTFT:p95<=1500", "stream total:p95<=3000", "Aggregated:failure_rate<=0.01"]


def test_the_solution_run_meets_the_thresholds() -> None:
    stats = read_stats(RECORDED / "solution_stats.csv")
    assert check(stats, [Threshold.parse(t) for t in THRESHOLDS]) == []
    assert stats["TTFT"].percentiles_ms["p95"] <= 400
    assert stats["/draft/stream"].percentiles_ms["p95"] < 50  # headers only: why TTFT is measured separately


def test_the_starter_run_breaks_them() -> None:
    stats = read_stats(RECORDED / "starter_stats.csv")
    violations = check(stats, [Threshold.parse(t) for t in THRESHOLDS])
    assert [v.split(":")[0] for v in violations] == ["TTFT", "stream total"]


def test_the_cli_fails_the_build_on_a_broken_threshold() -> None:
    args = ["load-check", str(RECORDED / "starter_stats.csv")]
    for t in THRESHOLDS:
        args += ["-t", t]
    assert CliRunner().invoke(app, args).exit_code == 1
    args[1] = str(RECORDED / "solution_stats.csv")
    assert CliRunner().invoke(app, args).exit_code == 0


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.mark.load
@pytest.mark.catches("latency-collapse")
def test_a_real_load_run_meets_the_thresholds(tmp_path: Path) -> None:
    port = _free_port()
    env = {**os.environ, "PYTHONPATH": str(Path(helios_ops.__file__).parents[1])}
    server = subprocess.Popen([sys.executable, "-m", "helios_ops", "serve", "--port", str(port)], env=env)
    try:
        for _ in range(100):
            try:
                httpx.get(f"http://127.0.0.1:{port}/healthz")
                break
            except httpx.TransportError:
                time.sleep(0.1)
        locust = [sys.executable, "-m", "locust", "-f", str(PROJECT / "load" / "locustfile.py")]
        options = ["--host", f"http://127.0.0.1:{port}", "--headless", "-u", "20", "-r", "20", "-t", "15s"]
        subprocess.run([*locust, *options, "--csv", str(tmp_path / "run"), "--only-summary"], check=True)
    finally:
        server.kill()  # a test target: no graceful shutdown to wait for
        server.wait()
    stats = read_stats(tmp_path / "run_stats.csv")
    assert check(stats, [Threshold.parse(t) for t in THRESHOLDS]) == []
