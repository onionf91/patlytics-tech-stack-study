from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration, read once from the environment (prefix PC_) or .env."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="PC_", extra="ignore")

    database_url: str = "sqlite+aiosqlite:///./dev.db"
    sql_echo: bool = False

    llm_provider: Literal["fake", "litellm"] = "fake"
    llm_model: str = "anthropic/claude-sonnet-5-5"
    llm_max_concurrency: int = 3
    llm_max_retries: int = 2
    # Seconds the fake provider waits per product, to make streaming visible in the UI.
    fake_llm_delay: float = 0.0

    cors_origins: list[str] = ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
