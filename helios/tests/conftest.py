"""Shared fixtures: a seeded temp data dir per test and an in-process TestClient (no network)."""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helios.main import create_app
from helios.seed import build
from helios.settings import Settings


@pytest.fixture(scope="session")
def seeded_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Seed once per test session; tests get their own copy."""
    path = tmp_path_factory.mktemp("seed")
    build(path, Settings().seed)
    return path


@pytest.fixture
def data_dir(seeded_template: Path, tmp_path: Path) -> Path:
    path = tmp_path / "data"
    shutil.copytree(seeded_template, path)
    return path


@pytest.fixture
def settings(data_dir: Path) -> Settings:
    return Settings(data_dir=data_dir)


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
