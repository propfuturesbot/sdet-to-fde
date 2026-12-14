"""Versioned releases and one-step rollback, with a fake runner and a scripted verifier."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pytest
from helios_deploy.release import Ledger, ReleaseError, deploy, rollback


@dataclass
class FakeRunner:
    started: list[str] = field(default_factory=list)
    broken: set[str] = field(default_factory=set)

    def run(self, tag: str) -> None:
        if tag in self.broken:
            raise subprocess.CalledProcessError(1, ["docker", "compose", "up"])
        self.started.append(tag)


def verifier(bad: set[str]) -> object:
    return lambda tag: [f"smoke working: {tag} answered 503"] if tag in bad else []


@pytest.fixture
def ledger(tmp_path: Path) -> Ledger:
    return Ledger(tmp_path / "releases.json", clock=lambda: datetime(2026, 12, 14, 9, 0, tzinfo=UTC))


def test_a_verified_release_becomes_the_running_one(ledger: Ledger) -> None:
    runner = FakeRunner()
    outcome = deploy("1.0.0", ledger, runner, verifier(set()))  # type: ignore[arg-type]
    assert outcome.verified and outcome.running == "1.0.0" and runner.started == ["1.0.0"]
    assert ledger.entries()[0].at == "2026-12-14T09:00:00Z"


def test_a_failed_release_puts_the_last_good_one_back(ledger: Ledger) -> None:
    runner = FakeRunner()
    deploy("1.0.0", ledger, runner, verifier(set()))  # type: ignore[arg-type]
    outcome = deploy("1.0.1", ledger, runner, verifier({"1.0.1"}))  # type: ignore[arg-type]
    assert not outcome.verified and outcome.running == "1.0.0"
    assert outcome.problems == ["smoke working: 1.0.1 answered 503"]
    assert runner.started == ["1.0.0", "1.0.1", "1.0.0"]
    assert ledger.running() == "1.0.0" and ledger.burned() == {"1.0.1"}


def test_a_release_that_cannot_even_start_is_rolled_back_too(ledger: Ledger) -> None:
    runner = FakeRunner(broken={"1.0.1"})
    deploy("1.0.0", ledger, runner, verifier(set()))  # type: ignore[arg-type]
    outcome = deploy("1.0.1", ledger, runner, verifier(set()))  # type: ignore[arg-type]
    assert outcome.running == "1.0.0" and "could not start 1.0.1" in outcome.problems[0]


def test_the_first_release_failing_leaves_nothing_running(ledger: Ledger) -> None:
    outcome = deploy("1.0.0", ledger, FakeRunner(), verifier({"1.0.0"}))  # type: ignore[arg-type]
    assert outcome.running is None


def test_a_burned_tag_is_never_deployed_again(ledger: Ledger) -> None:
    deploy("1.0.1", ledger, FakeRunner(), verifier({"1.0.1"}))  # type: ignore[arg-type]
    with pytest.raises(ReleaseError, match="immutable"):
        deploy("1.0.1", ledger, FakeRunner(), verifier(set()))  # type: ignore[arg-type]


def test_manual_rollback_is_one_step_and_burns_the_current_tag(ledger: Ledger) -> None:
    runner = FakeRunner()
    for tag in ("1.0.0", "1.1.0", "1.2.0"):
        deploy(tag, ledger, runner, verifier(set()))  # type: ignore[arg-type]
    assert rollback(ledger, runner) == "1.1.0"
    assert rollback(ledger, runner) == "1.0.0"  # each rollback steps back once more; no ping-pong
    assert ledger.good_stack() == ["1.0.0"] and ledger.burned() == {"1.1.0", "1.2.0"}
    with pytest.raises(ReleaseError, match="no earlier good version"):
        rollback(ledger, runner)
