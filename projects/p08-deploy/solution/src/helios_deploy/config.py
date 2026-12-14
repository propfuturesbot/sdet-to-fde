"""Configuration, from environment variables only: one image, many environments (lesson 8.6).

The image holds code, never settings. Whatever differs between the student's laptop, the customer's staging
and production (bucket name, model endpoint, the API key) arrives at run time. A missing variable fails at
start-up with every missing name at once, not at the first request that needs it.

The model's API key is read from a file when `LLM_API_KEY_FILE` is set (a Docker/Compose secret mounted at
/run/secrets/...), else from `LLM_API_KEY`. A file is better: an environment variable shows in
`docker inspect` and is inherited by every child process.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

REQUIRED = ("ASSISTANT_BUCKET", "ASSISTANT_LOG_GROUP")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    bucket: str
    log_group: str
    region: str = "us-east-1"
    version: str = "dev"
    llm_mode: Literal["live", "replay"] = "live"
    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = "qwen3:4b"
    llm_api_key: str = field(default="local", repr=False)  # repr=False: never in a log line or a traceback
    embed_url: str = "http://localhost:11434"
    data_dir: Path = Path("/app/data")
    """The recorded answers and the embedding cache (in the image, read-only)."""
    docs_dir: Path = Path("/tmp/helios-docs")
    """Where the documents are downloaded from storage at start-up (a tmpfs in the container)."""
    min_similarity: float = 0.62
    top_k: int = 5

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        missing = [name for name in REQUIRED if not env.get(name)]
        if missing:
            raise ConfigError(f"missing environment variable(s): {', '.join(missing)}")
        mode = env.get("LLM_MODE") or "live"
        if mode not in ("live", "replay"):
            raise ConfigError(f"LLM_MODE must be live or replay, not {mode!r}")
        return cls(
            bucket=env["ASSISTANT_BUCKET"],
            log_group=env["ASSISTANT_LOG_GROUP"],
            region=env.get("AWS_REGION", cls.region),
            version=env.get("APP_VERSION", cls.version),
            llm_mode="replay" if mode == "replay" else "live",
            llm_base_url=env.get("LLM_BASE_URL", cls.llm_base_url),
            llm_model=env.get("LLM_MODEL", cls.llm_model),
            llm_api_key=_secret(env, "LLM_API_KEY", cls.llm_api_key),
            embed_url=env.get("EMBED_URL", cls.embed_url),
            data_dir=Path(env.get("ASSISTANT_DATA_DIR", str(cls.data_dir))),
            docs_dir=Path(env.get("ASSISTANT_DOCS_DIR", str(cls.docs_dir))),
            min_similarity=float(env.get("ASSISTANT_MIN_SIMILARITY", cls.min_similarity)),
            top_k=int(env.get("ASSISTANT_TOP_K", cls.top_k)),
        )


def _secret(env: Mapping[str, str], name: str, default: str) -> str:
    """`NAME_FILE` (a mounted secret) wins over `NAME` (a plain variable)."""
    if path := env.get(f"{name}_FILE"):
        try:
            return Path(path).read_text().strip()
        except OSError as error:
            raise ConfigError(f"{name}_FILE={path} cannot be read: {error.strerror}") from None
    return env.get(name, default)
