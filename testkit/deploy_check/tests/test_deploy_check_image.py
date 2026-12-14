"""The image scanner on small `docker save`-format tarballs built here, so no Docker is needed."""

from __future__ import annotations

import hashlib
import io
import json
import tarfile
from pathlib import Path
from typing import Any

from deploy_check.image import check_dockerfile, scan_image_tar

FAKE_KEY = "fake" + "Q7m2Xv9LpR4tZ8wN3bY6cH1d"


def _tar_bytes(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def make_image(path: Path, layers: list[dict[str, bytes]], env: list[str], history: list[str]) -> Path:
    """The layout `docker save` writes since Docker 25 (OCI blobs, plus the legacy manifest.json)."""
    config: dict[str, Any] = {
        "config": {"Env": env},
        "history": [{"created_by": step} for step in history],
    }
    blobs = {"config": json.dumps(config).encode()} | {
        f"layer{i}": _tar_bytes(f) for i, f in enumerate(layers)
    }
    names = {key: f"blobs/sha256/{hashlib.sha256(data).hexdigest()}" for key, data in blobs.items()}
    manifest = [
        {
            "Config": names["config"],
            "RepoTags": ["assistant:test"],
            "Layers": [names[f"layer{i}"] for i in range(len(layers))],
        }
    ]
    files = {names[key]: data for key, data in blobs.items()} | {
        "manifest.json": json.dumps(manifest).encode()
    }
    path.write_bytes(_tar_bytes(files))
    return path


BASE = {"usr/lib/python3.12/os.py": b"token = 'x'", "etc/passwd": b"root:x:0:0"}
APP = {"app/src/main.py": b"print('hello')\n"}


def test_a_clean_image_passes(tmp_path: Path) -> None:
    image = make_image(tmp_path / "i.tar", [BASE, APP], ["PATH=/usr/bin", "APP_VERSION=1.0.0"], ["COPY app"])
    report = scan_image_tar(image)
    assert report.ok and report.layers == 2 and report.image == "assistant:test"


def test_env_and_history_leak_build_args(tmp_path: Path) -> None:
    history = [f"RUN |1 LLM_API_KEY={FAKE_KEY} /bin/sh -c pip install ."]
    image = make_image(tmp_path / "i.tar", [BASE], [f"LLM_API_KEY={FAKE_KEY}"], history)
    findings = scan_image_tar(image).findings
    assert [(f.source, f.rule) for f in findings] == [
        ("config: Env", "secret in ENV: LLM_API_KEY"),
        ("history step 1", "high-entropy LLM_API_KEY"),
    ]
    assert all(FAKE_KEY not in f.preview for f in findings)


def test_a_secret_deleted_in_a_later_layer_is_still_in_the_image(tmp_path: Path) -> None:
    leaked = {"app/.env": f"LLM_API_KEY={FAKE_KEY}\n".encode()}
    deleted = {"app/.wh..env": b""}
    findings = scan_image_tar(make_image(tmp_path / "i.tar", [BASE, leaked, deleted], [], [])).findings
    assert [(f.source, f.rule) for f in findings] == [
        ("layer 2: /app/.env", "secret-file"),
        ("layer 2: /app/.env", "high-entropy LLM_API_KEY"),
        ("layer 2: /app/.env", "secret-file"),
    ]
    assert findings[-1].note == "deleted in layer 3, but still readable in the earlier layer"


GOOD_DOCKERFILE = """\
FROM python:3.12-slim AS build
RUN pip install uv
FROM python:3.12-slim
ARG APP_VERSION=dev
ENV APP_VERSION=${APP_VERSION} \\
    PYTHONUNBUFFERED=1
# a comment that mentions LLM_API_KEY
USER 10001
CMD ["python", "-m", "app"]
"""


def test_a_good_dockerfile_passes() -> None:
    assert check_dockerfile(GOOD_DOCKERFILE) == []


def test_dockerfile_secrets_and_root_are_flagged() -> None:
    bad = "FROM python:3.12-slim\nARG LLM_API_KEY\nENV LLM_API_KEY=${LLM_API_KEY}\nCOPY .env /app/.env\n"
    rules = [(f.line, f.rule.split(" (")[0]) for f in check_dockerfile(bad)]
    assert rules == [
        (2, "secret in ARG: LLM_API_KEY"),
        (3, "secret in ENV: LLM_API_KEY"),
        (4, "secret file copied into a layer: .env"),
        (0, "runs as root: add a USER with a fixed non-zero uid"),
    ]


def test_each_stage_starts_as_root_again() -> None:
    assert check_dockerfile("FROM a\nUSER 10001\nFROM b\n")[0].rule.startswith("runs as root")
