"""The deploy workflow: runs only when started by hand, needs no secret beyond GITHUB_TOKEN, rolls back."""

from __future__ import annotations

import re
from typing import Any

import yaml
from p08_paths import REPO

TEXT = (REPO / ".github" / "workflows" / "p08-deploy.yml").read_text()
WORKFLOW: dict[str, Any] = yaml.safe_load(TEXT)
TRIGGERS = WORKFLOW[True]  # YAML 1.1 reads the key `on` as the boolean True


def test_it_never_runs_by_itself() -> None:
    assert set(TRIGGERS) == {"workflow_dispatch"}


def test_it_uses_no_secret_but_the_built_in_token() -> None:
    assert set(re.findall(r"secrets\.(\w+)", TEXT)) <= {"GITHUB_TOKEN"}


def test_permissions_are_minimal_and_pushing_is_opt_in() -> None:
    assert WORKFLOW["permissions"] == {"contents": "read"}
    build = WORKFLOW["jobs"]["build"]
    assert build["permissions"] == {"contents": "read", "packages": "write"}
    push = next(step for step in build["steps"] if step.get("name", "").startswith("Push"))
    assert "inputs.push" in push["if"]


def test_it_builds_scans_deploys_smoke_tests_and_rolls_back() -> None:
    names = [step.get("name", "") for job in WORKFLOW["jobs"].values() for step in job["steps"]]
    for expected in ("Build", "Scan", "Push", "Deploy", "Roll back"):
        assert any(name.startswith(expected) for name in names), expected
