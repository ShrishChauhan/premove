import pytest
from fastapi.testclient import TestClient
from taskiq import InMemoryBroker

from premove.main import create_app

DOC_ROUTES = ["/docs", "/redoc", "/openapi.json"]


@pytest.mark.parametrize("path", DOC_ROUTES)
def test_docs_routes_answer_locally(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    monkeypatch.setenv("APP_ENV", "local")
    # No `with`, so the lifespan never connects to Valkey or Postgres.
    client = TestClient(create_app(broker=InMemoryBroker()))

    assert client.get(path).status_code == 200


@pytest.mark.parametrize("path", DOC_ROUTES)
def test_docs_routes_vanish_in_production(monkeypatch: pytest.MonkeyPatch, path: str) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    client = TestClient(create_app(broker=InMemoryBroker()))

    assert client.get(path).status_code == 404


def test_production_app_still_builds_its_schema(monkeypatch: pytest.MonkeyPatch) -> None:
    # The API client export calls app.openapi() directly.
    monkeypatch.setenv("APP_ENV", "production")

    assert "/me" in create_app(broker=InMemoryBroker()).openapi()["paths"]
