from collections.abc import Iterator

import pytest
from conftest import DEAD_DATABASE_URL, DEAD_VALKEY_URL, make_test_settings
from fastapi import FastAPI
from fastapi.testclient import TestClient

from premove.db.engine import engine_options
from premove.settings import get_settings


def test_engine_options_read_the_pool_settings() -> None:
    settings = make_test_settings().model_copy(update={"db_pool_size": 7, "db_max_overflow": 2})

    assert engine_options(settings) == {"pool_size": 7, "max_overflow": 2}


@pytest.fixture
def fresh_settings() -> Iterator[None]:
    # The lifespan calls get_settings directly, so clear its cache around the test.
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_lifespan_engine_uses_the_pool_size(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch, fresh_settings: None
) -> None:
    monkeypatch.setenv("DB_POOL_SIZE", "3")
    # Nothing connects at startup. These keep the test independent of .env.
    monkeypatch.setenv("DATABASE_URL", DEAD_DATABASE_URL)
    monkeypatch.setenv("VALKEY_URL", DEAD_VALKEY_URL)

    with TestClient(app):
        assert app.state.db_engine.pool.size() == 3
