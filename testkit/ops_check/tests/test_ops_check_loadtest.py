"""Load-test thresholds on a Locust stats file."""

from __future__ import annotations

from pathlib import Path

import pytest
from ops_check import Threshold, check, read_stats

HEADER = (
    "Type,Name,Request Count,Failure Count,Median Response Time,Average Response Time,Min Response Time,"
    "Max Response Time,Average Content Size,Requests/s,Failures/s,50%,66%,75%,80%,90%,95%,98%,99%,99.9%,"
    "99.99%,100%"
)
ROWS = [
    "POST,/draft/stream,100,2,3,3,1,9,0,6.6,0.1,3,3,3,4,5,6,8,9,9,9,9",
    "SSE,TTFT,98,0,310,320,300,900,0,6.5,0,310,310,320,330,400,700,880,900,900,900,900",
    ",Aggregated,198,2,300,200,1,900,0,13.1,0.1,300,310,310,320,400,700,880,900,900,900,900",
]


@pytest.fixture
def stats_file(tmp_path: Path) -> Path:
    path = tmp_path / "run_stats.csv"
    path.write_text("\n".join([HEADER, *ROWS]) + "\n")
    return path


def test_read_stats(stats_file: Path) -> None:
    stats = read_stats(stats_file)
    assert set(stats) == {"/draft/stream", "TTFT", "Aggregated"}
    ttft = stats["TTFT"]
    assert (ttft.requests, ttft.percentiles_ms["p95"], ttft.rps) == (98, 700.0, 6.5)
    assert stats["/draft/stream"].failure_rate == 0.02


def test_thresholds_pass_fail_and_missing_rows(stats_file: Path) -> None:
    stats = read_stats(stats_file)
    ok = [Threshold.parse(t) for t in ["TTFT:p95<=700", "Aggregated:rps>=10", "TTFT : p99 <= 1000"]]
    assert check(stats, ok) == []
    broken = [Threshold.parse(t) for t in ["TTFT:p95<=500", "Aggregated:failure_rate<=0.005", "Nope:p95<=1"]]
    assert check(stats, broken) == [
        "TTFT:p95<=500: measured 700",
        "Aggregated:failure_rate<=0.005: measured 0.010101",
        "Nope:p95<=1: no requests named 'Nope' in the stats",
    ]


def test_bad_thresholds_are_rejected(stats_file: Path) -> None:
    with pytest.raises(ValueError, match="not a threshold"):
        Threshold.parse("TTFT p95 under 500")
    with pytest.raises(ValueError, match="unknown metric"):
        check(read_stats(stats_file), [Threshold.parse("TTFT:p42<=1")])
