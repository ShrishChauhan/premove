from fastapi import FastAPI
from fastapi.testclient import TestClient

from premove.health.router import postgres_is_up


def test_healthz_ok_when_postgres_answers(app: FastAPI, client: TestClient) -> None:
    app.dependency_overrides[postgres_is_up] = lambda: True

    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "postgres": "up"}


def test_healthz_503_when_postgres_down(client: TestClient) -> None:
    response = client.get("/healthz")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "postgres": "down"}


def test_healthz_needs_no_token(app: FastAPI, client: TestClient) -> None:
    app.dependency_overrides[postgres_is_up] = lambda: True

    response = client.get("/healthz")

    assert response.status_code != 401
