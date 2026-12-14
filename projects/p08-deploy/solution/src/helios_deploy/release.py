"""Versioned releases and a one-step rollback (lesson 8.21).

Every image gets an immutable tag (a version or a git sha; never `latest`, which means "whatever was pushed
last" and cannot be rolled back to). The ledger is an append-only list of (tag, verdict). From it:

- the *good stack*: tags that passed verification and were never rolled back, in deploy order;
- the running version is the top of that stack, and "rollback" means "run the one below it".

A tag that failed or was rolled back is never deployed again: fix it, and ship a new tag. That rule is what
makes "the last good version" a well-defined thing.

`deploy` = run the new tag, verify, and on failure put the last good tag back before anyone is paged. The
runner (Docker Compose, or anything else) and the verifier are injected, so the logic is tested with fakes.
"""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

Verdict = Literal["good", "bad", "rolled-back"]


class Runner(Protocol):
    def run(self, tag: str) -> None: ...


Verifier = Callable[[str], list[str]]
"""Given the tag just started, the list of problems found (empty means verified)."""


class ReleaseError(RuntimeError):
    pass


@dataclass(frozen=True)
class Entry:
    tag: str
    verdict: Verdict
    at: str
    detail: str = ""


@dataclass(frozen=True)
class Outcome:
    tag: str
    verified: bool
    running: str | None
    problems: list[str]


class Ledger:
    """The release history as a JSON file (in a team: an S3 object, a table, or the deploy tool's store)."""

    def __init__(self, path: Path, clock: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self.path = path
        self.clock = clock

    def entries(self) -> list[Entry]:
        if not self.path.exists():
            return []
        return [Entry(**item) for item in json.loads(self.path.read_text())]

    def append(self, tag: str, verdict: Verdict, detail: str = "") -> None:
        at = self.clock().isoformat().replace("+00:00", "Z")
        entries = [*self.entries(), Entry(tag, verdict, at, detail)]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps([asdict(e) for e in entries], indent=2) + "\n")

    def burned(self) -> set[str]:
        return {e.tag for e in self.entries() if e.verdict != "good"}

    def good_stack(self) -> list[str]:
        """Good tags in deploy order, each once (at its latest position), minus burned ones.

        Walking the history backwards with a `seen` set keeps each tag's latest position in O(n); removing
        and re-appending in a list would be O(n) per entry, O(n^2) in all."""
        burned, seen = self.burned(), set()
        stack: list[str] = []
        for entry in reversed(self.entries()):
            if entry.verdict == "good" and entry.tag not in burned and entry.tag not in seen:
                seen.add(entry.tag)
                stack.append(entry.tag)
        return stack[::-1]

    def running(self) -> str | None:
        stack = self.good_stack()
        return stack[-1] if stack else None


def deploy(tag: str, ledger: Ledger, runner: Runner, verify: Verifier) -> Outcome:
    if tag in ledger.burned():
        raise ReleaseError(f"{tag} failed or was rolled back before; tags are immutable, build a new one")
    previous = ledger.running()
    try:
        runner.run(tag)
        problems = verify(tag)
    except (OSError, subprocess.CalledProcessError) as error:
        problems = [f"could not start {tag}: {error}"]
    if not problems:
        ledger.append(tag, "good")
        return Outcome(tag, True, tag, [])
    ledger.append(tag, "bad", "; ".join(problems))
    if previous is not None:
        runner.run(previous)
    return Outcome(tag, False, previous, problems)


def rollback(ledger: Ledger, runner: Runner) -> str:
    """Run the last good version before the current one, and burn the current one."""
    stack = ledger.good_stack()
    if len(stack) < 2:
        raise ReleaseError("there is no earlier good version to roll back to")
    current, target = stack[-1], stack[-2]
    runner.run(target)
    ledger.append(current, "rolled-back", f"rolled back to {target}")
    return target


@dataclass(frozen=True)
class ComposeRunner:
    """Recreate only the app container from `helios-assistant:<tag>`; storage and the proxies stay."""

    compose_file: Path
    project: str = "p08-customer"

    def run(self, tag: str) -> None:
        env = {**os.environ, "P08_IMAGE_TAG": tag}
        command = ["docker", "compose", "-p", self.project, "-f", str(self.compose_file)]
        subprocess.run([*command, "up", "-d", "--no-deps", "--wait", "app"], check=True, env=env)

    def logs(self, service: str, since: str) -> list[str]:
        command = [
            "docker",
            "compose",
            "-p",
            self.project,
            "-f",
            str(self.compose_file),
            "logs",
            "--no-color",
        ]
        result = subprocess.run(
            [*command, "--since", since, service], check=True, capture_output=True, text=True
        )
        return result.stdout.splitlines()


def harness_verifier(url: str, compose: ComposeRunner, allow_file: Path) -> Verifier:
    """The deploy verification harness: the three smoke checks, then the egress proxy's log since the checks
    started (a forbidden call made while answering shows up as a denied host). Runs on the deployer's
    machine, so it uses testkit's deploy_check, which is not in the image."""
    import httpx
    from deploy_check import AllowList, check_proxy_log, run_smoke

    allow = AllowList.parse(allow_file.read_text().splitlines())

    def verify(tag: str) -> list[str]:
        since = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
        with httpx.Client(base_url=url, timeout=httpx.Timeout(120.0, connect=5.0)) as client:
            smoke = run_smoke(client, expect_version=tag, timeout_s=60)
        problems = [f"smoke {r.name}: {r.detail}" for r in smoke if not r.ok]
        report = check_proxy_log(compose.logs("egress-proxy", since), allow)
        problems += [f"egress denied: {target} x{count}" for target, count in report.denied.items()]
        problems += [f"egress not approved: {target}" for target in report.off_list]
        return problems

    return verify
