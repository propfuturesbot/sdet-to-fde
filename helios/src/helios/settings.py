"""Runtime settings, read from the environment (prefix HELIOS_)."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HELIOS_", env_file=".env", extra="ignore")

    data_dir: Path = Path("data/generated")
    port: int = 8000
    token_ttl: int = 900
    rate_limit_per_minute: int = 120
    seed: int = 20261213

    @property
    def helpdesk_db_url(self) -> str:
        return f"sqlite:///{self.data_dir / 'helpdesk.db'}"

    @property
    def billing_db_url(self) -> str:
        return f"sqlite:///{self.data_dir / 'billing.db'}"


def get_settings() -> Settings:
    return Settings()
