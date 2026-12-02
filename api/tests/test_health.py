import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from premove.health.router import HealthCache, postgres_is_up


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


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


class CountingCheck:
    def __init__(self, result: bool = True) -> None:
        self.calls = 0
        self.result = result

    async def __call__(self) -> bool:
        self.calls += 1
        # Yield to the loop, so parallel callers overlap inside the check.
        await asyncio.sleep(0)
        return self.result


@pytest.mark.anyio
async def test_health_cache_runs_the_check_once_inside_the_window() -> None:
    clock, check = FakeClock(), CountingCheck()
    cache = HealthCache(clock=clock)

    await cache.get(5.0, check)
    clock.now += 4.9
    up = await cache.get(5.0, check)

    assert up is True
    assert check.calls == 1


@pytest.mark.anyio
async def test_health_cache_reruns_the_check_after_the_window() -> None:
    clock, check = FakeClock(), CountingCheck()
    cache = HealthCache(clock=clock)

    await cache.get(5.0, check)
    clock.now += 5.0
    await cache.get(5.0, check)

    assert check.calls == 2


@pytest.mark.anyio
async def test_health_cache_shares_one_check_between_parallel_calls() -> None:
    check = CountingCheck()
    cache = HealthCache(clock=FakeClock())

    results = await asyncio.gather(*(cache.get(5.0, check) for _ in range(3)))

    assert results == [True, True, True]
    assert check.calls == 1


@pytest.mark.anyio
async def test_health_cache_keeps_a_down_result() -> None:
    clock, check = FakeClock(), CountingCheck(result=False)
    cache = HealthCache(clock=clock)

    await cache.get(5.0, check)
    clock.now += 1.0
    up = await cache.get(5.0, check)

    assert up is False
    assert check.calls == 1
