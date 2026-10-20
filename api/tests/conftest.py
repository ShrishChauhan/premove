from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool
from taskiq import InMemoryBroker

from premove.db.engine import asyncpg_url
from premove.main import create_app
from premove.settings import Settings, get_settings

# Nothing listens on port 1, so a connection attempt fails fast.
DEAD_DATABASE_URL = "postgresql://user:pass@127.0.0.1:1/premove"
DEAD_VALKEY_URL = "redis://127.0.0.1:1/0"

ROOT_PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"


@pytest.fixture
def app() -> FastAPI:
    # The in-memory broker keeps tests off Valkey.
    app = create_app(broker=InMemoryBroker())
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url=DEAD_DATABASE_URL, valkey_url=DEAD_VALKEY_URL
    )
    return app


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client


class DbTestSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: PostgresDsn
    test_database_url: PostgresDsn


def check_test_database(test_url: str, dev_url: str) -> None:
    # The DB fixtures drop every table. Refuse any database that is not clearly a test one.
    test_name = urlsplit(test_url).path.lstrip("/")
    dev_name = urlsplit(dev_url).path.lstrip("/")
    if not test_name.endswith("_test"):
        raise RuntimeError(f"TEST_DATABASE_URL names '{test_name}'. Its name must end in _test.")
    if test_name == dev_name:
        raise RuntimeError(f"TEST_DATABASE_URL and DATABASE_URL both name '{test_name}'.")


def alembic_config(url: str) -> Config:
    config = Config(toml_file=str(ROOT_PYPROJECT))
    # env.py reads this before falling back to Settings.
    config.attributes["database_url"] = url
    return config


@pytest.fixture(scope="session")
def migrated_db() -> Iterator[str]:
    settings = DbTestSettings()
    url = str(settings.test_database_url)
    check_test_database(url, str(settings.database_url))
    config = alembic_config(url)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    yield url
    command.downgrade(config, "base")


@pytest.fixture
async def db(migrated_db: str) -> AsyncIterator[AsyncConnection]:
    # Every test runs in one transaction that is rolled back, so tests never see each other's rows.
    engine = create_async_engine(asyncpg_url(migrated_db), poolclass=NullPool)
    async with engine.connect() as conn:
        transaction = await conn.begin()
        try:
            yield conn
        finally:
            await transaction.rollback()
    await engine.dispose()
