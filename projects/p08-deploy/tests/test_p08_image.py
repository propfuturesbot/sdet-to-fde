"""Secrets in the image (8.8, 8.25): the Dockerfile, the build context and, with Docker, the built image."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest
from deploy_check import check_dockerfile, scan_image_tar
from p08_paths import REPO

# A developer's key, as it might be passed to a build. Built at run time: no secret-shaped literal here.
FAKE_KEY = "fake" + "Q7m2Xv9LpR4tZ8wN3bY6cH1d"


@pytest.mark.catches("secret-in-image")
def test_the_dockerfile_puts_no_secret_in_any_layer(tree: Path) -> None:
    assert check_dockerfile((tree / "Dockerfile").read_text(), "Dockerfile") == []


def test_the_build_context_leaves_secret_files_out(tree: Path) -> None:
    """`COPY . .` would take `.env` along; the repo's .dockerignore keeps it out of every build context."""
    ignored = (REPO / ".dockerignore").read_text().splitlines()
    assert ".env" in ignored and ".env.*" in ignored
    sources = re.findall(r"^COPY (?!--from)(\S+)", (tree / "Dockerfile").read_text(), flags=re.M)
    assert sources and all((REPO / source).exists() for source in sources)


def test_the_image_runs_as_a_fixed_non_root_user(tree: Path) -> None:
    users = re.findall(r"^USER (\S+)", (tree / "Dockerfile").read_text(), flags=re.M)
    assert users and users[-1].isdigit() and int(users[-1]) >= 1000


@pytest.mark.docker
@pytest.mark.catches("secret-in-image")
def test_the_built_image_holds_no_secret(tree: Path, tmp_path: Path) -> None:
    """Build the tree's image the way a developer might (key in the shell, passed along as a build arg), save
    it as `docker save` does, and scan the config, history and every layer."""
    tag = f"helios-assistant:secret-check-{tree.name}"
    build = ["docker", "build", "-q", "-f", str(tree / "Dockerfile"), "-t", tag]
    subprocess.run(
        [*build, "--build-arg", f"LLM_API_KEY={FAKE_KEY}", str(REPO)], check=True, capture_output=True
    )
    try:
        subprocess.run(["docker", "save", tag, "-o", str(tmp_path / "image.tar")], check=True)
        report = scan_image_tar(tmp_path / "image.tar")
    finally:
        subprocess.run(["docker", "rmi", "-f", tag], capture_output=True)
    assert report.ok, report.findings
