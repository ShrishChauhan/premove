from fastapi.testclient import TestClient
from taskiq import InMemoryBroker

from premove.auth.dependencies import require_user
from premove.auth.rate_limit import rate_limit
from premove.jobs.names import PING
from premove.main import create_app


def test_ping_route_401_without_cookie(client: TestClient) -> None:
    response = client.post("/jobs/ping")

    assert response.status_code == 401


def test_ping_route_queues_job() -> None:
    # await_inplace runs the task before kiq returns, so the test needs no waiting.
    broker = InMemoryBroker(await_inplace=True)
    calls: list[str] = []

    async def stub_ping() -> str:
        calls.append("ping")
        return "pong"

    broker.register_task(stub_ping, task_name=PING)
    app = create_app(broker=broker)
    app.dependency_overrides[require_user] = lambda: None
    # This app skips the conftest fixture. Keep the limiter off Valkey.
    app.dependency_overrides[rate_limit] = lambda: None

    with TestClient(app) as client:
        response = client.post("/jobs/ping")

    assert response.status_code == 202
    assert response.json()["task_id"]
    assert calls == ["ping"]
