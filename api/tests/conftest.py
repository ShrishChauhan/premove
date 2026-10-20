from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from taskiq import InMemoryBroker

from premove.main import create_app
from premove.settings import Settings, get_settings

# Nothing listens on port 1, so a connection attempt fails fast.
DEAD_DATABASE_URL = "postgresql://user:pass@127.0.0.1:1/premove"
DEAD_VALKEY_URL = "redis://127.0.0.1:1/0"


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
