"""Configuration from the environment only (8.6) and the API key passed at run time (8.7)."""

from __future__ import annotations

from pathlib import Path

import pytest
from helios_deploy.config import ConfigError, Settings

BASE = {"ASSISTANT_BUCKET": "docs", "ASSISTANT_LOG_GROUP": "/helios/assistant"}
FAKE_KEY = "fake" + "Q7m2Xv9LpR4tZ8wN3bY6cH1d"


def test_defaults_and_overrides() -> None:
    settings = Settings.from_env(
        {**BASE, "LLM_MODE": "replay", "ASSISTANT_TOP_K": "3", "APP_VERSION": "1.2.0"}
    )
    assert (settings.bucket, settings.llm_mode, settings.top_k, settings.version) == (
        "docs",
        "replay",
        3,
        "1.2.0",
    )
    assert Settings.from_env(BASE).llm_mode == "live"


def test_every_missing_variable_is_named_at_once() -> None:
    with pytest.raises(ConfigError, match="ASSISTANT_BUCKET, ASSISTANT_LOG_GROUP"):
        Settings.from_env({})


def test_a_bad_mode_fails_at_start_up() -> None:
    with pytest.raises(ConfigError, match="LLM_MODE"):
        Settings.from_env({**BASE, "LLM_MODE": "record"})


def test_the_key_file_wins_over_the_variable(tmp_path: Path) -> None:
    secret = tmp_path / "llm_api_key"
    secret.write_text(FAKE_KEY + "\n")
    env = {**BASE, "LLM_API_KEY": "from-the-environment", "LLM_API_KEY_FILE": str(secret)}
    assert Settings.from_env(env).llm_api_key == FAKE_KEY
    assert Settings.from_env({**BASE, "LLM_API_KEY": FAKE_KEY}).llm_api_key == FAKE_KEY


def test_an_unreadable_key_file_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="LLM_API_KEY_FILE"):
        Settings.from_env({**BASE, "LLM_API_KEY_FILE": str(tmp_path / "missing")})


def test_the_key_never_appears_in_a_repr() -> None:
    settings = Settings.from_env({**BASE, "LLM_API_KEY": FAKE_KEY})
    assert FAKE_KEY not in repr(settings) and "llm_api_key" not in repr(settings)
