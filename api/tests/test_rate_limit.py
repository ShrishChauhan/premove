import logging
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from conftest import MemoryRateLimiter, make_test_settings
from fastapi import FastAPI
from fastapi.testclient import TestClient
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError

from premove.auth.dependencies import require_user
from premove.auth.rate_limit import BREAKER_SECONDS, ValkeyRateLimiter, rate_key
from premove.auth.sessions import SessionUser
from premove.settings import get_settings

LIMIT = 3


def as_user(app: FastAPI, user_id: UUID) -> None:
    """Sign the test client in as `user_id` without a database."""
    user = SessionUser(
        session_id=uuid4(),
        user_id=user_id,
        expires_at=datetime.now(UTC) + timedelta(days=1),
        display_name="Tester",
        lichess_username=None,
        email=None,
    )
    app.dependency_overrides[require_user] = lambda: user


@pytest.fixture
def low_limit(app: FastAPI) -> None:
    settings = make_test_settings().model_copy(update={"rate_limit_per_minute": LIMIT})
    app.dependency_overrides[get_settings] = lambda: settings


def test_request_over_the_limit_gets_429_with_retry_after(
    app: FastAPI, client: TestClient, low_limit: None
) -> None:
    as_user(app, uuid4())

    passed = [client.get("/me").status_code for _ in range(LIMIT)]
    over = client.get("/me")

    assert passed == [200] * LIMIT
    assert over.status_code == 429
    assert 1 <= int(over.headers["Retry-After"]) <= 60


def test_limit_counts_each_user_apart(app: FastAPI, client: TestClient, low_limit: None) -> None:
    as_user(app, uuid4())
    for _ in range(LIMIT + 1):
        client.get("/me")

    as_user(app, uuid4())

    assert client.get("/me").status_code == 200


def test_public_routes_are_not_counted(client: TestClient, rate_limiter: MemoryRateLimiter) -> None:
    client.get("/healthz")
    client.get("/auth/lichess/start", follow_redirects=False)

    assert rate_limiter.counts == {}


def test_limiter_error_lets_the_request_through(
    app: FastAPI, client: TestClient, rate_limiter: MemoryRateLimiter, low_limit: None
) -> None:
    as_user(app, uuid4())
    rate_limiter.down = True

    statuses = [client.get("/me").status_code for _ in range(LIMIT + 1)]

    assert statuses == [200] * (LIMIT + 1)


def test_rate_key_names_the_user_and_the_epoch_minute() -> None:
    user_id = uuid4()

    assert rate_key(user_id, 120.0) == f"rl:{user_id}:2"
    assert rate_key(user_id, 179.9) == f"rl:{user_id}:2"


class FakePipeline:
    def __init__(self, client: "FakeValkey") -> None:
        self.client = client
        self.key = ""

    def incr(self, key: str) -> None:
        self.key = key
        self.client.commands.append(("incr", key))

    def expire(self, key: str, seconds: int) -> None:
        self.client.commands.append(("expire", key, seconds))

    async def execute(self) -> list[Any]:
        self.client.executes += 1
        if self.client.down:
            raise RedisConnectionError("refused")
        self.client.counts[self.key] = self.client.counts.get(self.key, 0) + 1
        return [self.client.counts[self.key], True]


class FakeValkey:
    def __init__(self, down: bool = False) -> None:
        self.down = down
        self.executes = 0
        self.commands: list[tuple[Any, ...]] = []
        self.counts: dict[str, int] = {}

    def pipeline(self, transaction: bool = True) -> FakePipeline:
        return FakePipeline(self)


class Clock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def limiter_on(valkey: FakeValkey, monotonic: Clock) -> ValkeyRateLimiter:
    return ValkeyRateLimiter(cast(Redis, valkey), wall=lambda: 600.0, monotonic=monotonic)


@pytest.mark.anyio
async def test_valkey_limiter_counts_in_the_minute_key() -> None:
    valkey = FakeValkey()
    user_id = uuid4()

    count = await limiter_on(valkey, Clock(0.0)).hit(user_id)

    assert count == 1
    assert valkey.commands == [("incr", f"rl:{user_id}:10"), ("expire", f"rl:{user_id}:10", 60)]


@pytest.mark.anyio
async def test_valkey_error_opens_the_breaker_with_one_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    limiter = limiter_on(FakeValkey(down=True), Clock(0.0))

    with caplog.at_level(logging.WARNING):
        first = await limiter.hit(uuid4())
        second = await limiter.hit(uuid4())

    assert first is None and second is None
    assert len([r for r in caplog.records if "rate limiter" in r.message.lower()]) == 1


@pytest.mark.anyio
async def test_open_breaker_makes_no_valkey_call() -> None:
    valkey, clock = FakeValkey(down=True), Clock(0.0)
    limiter = limiter_on(valkey, clock)
    await limiter.hit(uuid4())
    valkey.down = False

    clock.now = BREAKER_SECONDS - 0.1
    count = await limiter.hit(uuid4())

    assert count is None
    assert valkey.executes == 1


@pytest.mark.anyio
async def test_breaker_tries_valkey_again_after_30_s() -> None:
    valkey, clock = FakeValkey(down=True), Clock(0.0)
    limiter = limiter_on(valkey, clock)
    await limiter.hit(uuid4())
    valkey.down = False

    clock.now = BREAKER_SECONDS
    count = await limiter.hit(uuid4())

    assert count == 1
    assert valkey.executes == 2
