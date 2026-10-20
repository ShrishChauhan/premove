from functools import lru_cache

from pydantic import PostgresDsn, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Reads .env from the working directory. Run the api from the repo root.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: PostgresDsn
    valkey_url: RedisDsn
    healthz_timeout_s: float = 2.0


@lru_cache
def get_settings() -> Settings:
    # Used as a FastAPI dependency, so tests replace it with dependency_overrides.
    return Settings()
