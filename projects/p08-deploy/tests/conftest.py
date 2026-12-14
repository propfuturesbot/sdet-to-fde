"""Shared test setup: the tree under test, project 6 on the path, moto, and the Docker opt-in."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from _tree import use_tree
from p08_paths import HELP_CENTRE, P06


@pytest.hookimpl(trylast=True)
def pytest_configure(config: pytest.Config) -> None:
    """The chosen tree first; project 6's solution last (appended), so when a whole-repo run has already put
    project 6's own tree on the path, that one is used and the module is not imported twice."""
    use_tree(__file__)
    p06_src = str(P06 / "solution" / "src")
    if p06_src not in sys.path:
        sys.path.append(p06_src)
    config.addinivalue_line("markers", "docker: builds images with the local Docker (opt in: SDET_DOCKER=1)")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if docker_enabled():
        return
    skip = pytest.mark.skip(reason="needs Docker and SDET_DOCKER=1 (builds images: slow, uses the network)")
    for item in items:
        if "docker" in item.keywords:
            item.add_marker(skip)


def docker_enabled() -> bool:
    if os.environ.get("SDET_DOCKER") != "1" or shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


@pytest.fixture
def tree() -> Path:
    """The tree under test (solution/ or starter/)."""
    import helios_deploy

    return Path(helios_deploy.__file__).resolve().parents[2]


@pytest.fixture
def aws_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fake credentials and no endpoint override: boto3 must never find real ones, even by accident."""
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "testing")
    for name in ("AWS_PROFILE", "AWS_SESSION_TOKEN", "AWS_ENDPOINT_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")


@pytest.fixture
def aws(aws_env: None) -> Iterator[None]:
    from moto import mock_aws

    with mock_aws():
        yield


@pytest.fixture(scope="session")
def docs_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The documents as the deployer publishes them: articles/, files/ (PDFs), internal/."""
    root = tmp_path_factory.mktemp("publish")
    shutil.copytree(HELP_CENTRE / "articles", root / "articles")
    shutil.copytree(HELP_CENTRE / "files", root / "files")
    shutil.copytree(P06 / "data" / "internal", root / "internal")
    return root
