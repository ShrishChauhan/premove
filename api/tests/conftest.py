from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlsplit
from uuid import UUID

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute, iter_route_contexts
from fastapi.testclient import TestClient
from pydantic import PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool
from taskiq import InMemoryBroker

from premove.auth.dependencies import require_user
from premove.auth.rate_limit import get_rate_limiter
from premove.auth.sessions import SESSION_COOKIE, create_session
from premove.db.engine import asyncpg_url
from premove.db.session import get_db
from premove.main import create_app
from premove.sessions.cache import get_today_cache
from premove.sessions.schemas import TodayEntry
from premove.settings import Settings, get_settings

# Nothing listens on port 1, so a connection attempt fails fast.
DEAD_DATABASE_URL = "postgresql://user:pass@127.0.0.1:1/premove"
DEAD_VALKEY_URL = "redis://127.0.0.1:1/0"

ROOT_PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"


APP_URL = "http://127.0.0.1:3000"
# Not a real host. Tests mock every Lichess call.
LICHESS_URL = "https://lichess.test"


def make_test_settings() -> Settings:
    # Explicit values beat a local .env, so tests see the production cookie flags.
    return Settings(
        database_url=DEAD_DATABASE_URL,
        valkey_url=DEAD_VALKEY_URL,
        app_url=APP_URL,
        cookie_secure=True,
        lichess_url=LICHESS_URL,
        lichess_client_id="premove-test",
        google_client_id="google-test-client",
        google_client_secret="google-test-secret",
    )


@pytest.fixture
def app() -> FastAPI:
    # The in-memory broker keeps tests off Valkey.
    app = create_app(broker=InMemoryBroker())
    app.dependency_overrides[get_settings] = make_test_settings
    app.dependency_overrides[get_db] = no_db
    # An in-memory cache keeps route tests off Valkey.
    cache = MemoryTodayCache()
    app.dependency_overrides[get_today_cache] = lambda: cache
    # An in-memory rate limiter keeps signed-in route tests off Valkey.
    limiter = MemoryRateLimiter()
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    return app


class MemoryRateLimiter:
    """A `RateLimiter` in a dict, for tests. One window that never ends."""

    def __init__(self) -> None:
        self.counts: dict[UUID, int] = {}
        # True makes every hit fail, like a Valkey outage.
        self.down = False

    async def hit(self, user_id: UUID) -> int | None:
        if self.down:
            return None
        self.counts[user_id] = self.counts.get(user_id, 0) + 1
        return self.counts[user_id]


@pytest.fixture
def rate_limiter(app: FastAPI) -> MemoryRateLimiter:
    """The in-memory rate limiter the `app` fixture installed."""
    return cast(MemoryRateLimiter, app.dependency_overrides[get_rate_limiter]())


class MemoryTodayCache:
    """A `TodayCache` in a dict, for tests."""

    def __init__(self) -> None:
        self.entries: dict[UUID, TodayEntry] = {}

    async def get(self, user_id: UUID) -> TodayEntry | None:
        return self.entries.get(user_id)

    async def put(self, user_id: UUID, entry: TodayEntry) -> None:
        self.entries[user_id] = entry

    async def drop(self, user_id: UUID) -> None:
        self.entries.pop(user_id, None)


@pytest.fixture
def today_cache(app: FastAPI) -> MemoryTodayCache:
    """The in-memory cache the `app` fixture installed."""
    return cast(MemoryTodayCache, app.dependency_overrides[get_today_cache]())


async def no_db() -> AsyncIterator[AsyncConnection]:
    # A stand-in for tests that never reach the database. Tests that do use `api`.
    yield cast(AsyncConnection, object())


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


@pytest.fixture
async def api(app: FastAPI, db: AsyncConnection) -> AsyncIterator[httpx.AsyncClient]:
    # Same event loop as `db`, so requests share its rolled-back transaction.
    async def use_test_db() -> AsyncIterator[AsyncConnection]:
        yield db

    app.dependency_overrides[get_db] = use_test_db
    # https, so the client sends Secure cookies back.
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="https://test") as client:
        yield client


async def sign_in(db: AsyncConnection, client: httpx.AsyncClient, username: str = "Magnus") -> UUID:
    """Create a user with a Lichess account and a session, and give the client its cookie."""
    result = await db.execute(
        text("INSERT INTO users (display_name) VALUES (:name) RETURNING id"), {"name": username}
    )
    user_id: UUID = result.scalar_one()
    await db.execute(
        text(
            "INSERT INTO linked_accounts (user_id, provider, provider_user_id, username)"
            " VALUES (:user_id, 'lichess', :id, :username)"
        ),
        {"user_id": user_id, "id": username.lower(), "username": username},
    )
    token = await create_session(db, user_id)
    client.cookies.set(SESSION_COOKIE, token)
    return user_id


def dependency_calls(dependant: Dependant) -> set[Callable[..., Any]]:
    """Every dependency function the route runs, at any depth."""
    calls: set[Callable[..., Any]] = set()
    for sub in dependant.dependencies:
        if sub.call is not None:
            calls.add(sub.call)
        calls |= dependency_calls(sub)
    return calls


def api_routes(app: FastAPI) -> Iterator[tuple[str, str, Dependant]]:
    """Method, full path and dependant of every API route, through nested routers.

    FastAPI 0.163 keeps included routers nested, so `app.routes` holds no `APIRoute`.
    `iter_route_contexts` walks them, with router-level dependencies included.
    """
    for context in iter_route_contexts(app.routes):
        if isinstance(context.original_route, APIRoute) and context.path is not None:
            for method in sorted(context.methods or ()):
                yield method, context.path, context.dependant


def signed_in_routes(app: FastAPI) -> set[tuple[str, str]]:
    """Method and path of every API route that runs `require_user`."""
    return {
        (method, path)
        for method, path, dependant in api_routes(app)
        if require_user in dependency_calls(dependant)
    }
