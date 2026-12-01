from datetime import UTC, datetime
from typing import Any, Self
from uuid import UUID

import pytest
from conftest import DEAD_VALKEY_URL
from redis.exceptions import ConnectionError as RedisConnectionError

from premove.coach.gateway import StoreError, Usage
from premove.coach.store import CACHE_TTL_SECONDS, COUNTER_TTL_SECONDS, ValkeyCoachStore, connect

pytestmark = pytest.mark.anyio

USER = UUID("00000000-0000-0000-0000-000000000001")
NOW = datetime(2026, 12, 1, 23, 30, tzinfo=UTC)
USER_KEY = f"coach:user:{USER}:2026-12-01"
TOKENS_KEY = "coach:tokens:2026-12-01"
REQUESTS_KEY = "coach:requests:2026-12-01"


class FakeRedis:
    """The redis-py calls the store makes, in a dict. `down` makes every call fail."""

    def __init__(self, down: bool = False) -> None:
        self.down = down
        self.values: dict[str, bytes] = {}
        self.ttl: dict[str, int] = {}

    def _check(self) -> None:
        if self.down:
            raise RedisConnectionError("valkey down")

    async def get(self, key: str) -> bytes | None:
        self._check()
        return self.values.get(key)

    async def set(self, key: str, value: str, ex: int) -> None:
        self._check()
        self.values[key], self.ttl[key] = value.encode(), ex

    async def mget(self, keys: list[str]) -> list[bytes | None]:
        self._check()
        return [self.values.get(k) for k in keys]

    def pipeline(self, transaction: bool) -> "FakePipeline":
        assert transaction
        return FakePipeline(self)


class FakePipeline:
    def __init__(self, redis: FakeRedis) -> None:
        self.redis = redis
        self.calls: list[tuple[str, str, int]] = []

    def incrby(self, key: str, amount: int) -> None:
        self.calls.append(("incrby", key, amount))

    def expire(self, key: str, seconds: int) -> None:
        self.calls.append(("expire", key, seconds))

    async def execute(self) -> list[Any]:
        self.redis._check()
        for name, key, n in self.calls:
            if name == "incrby":
                self.redis.values[key] = str(int(self.redis.values.get(key, b"0")) + n).encode()
            else:
                self.redis.ttl[key] = n
        return []

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None


def store(redis: FakeRedis) -> ValkeyCoachStore:
    return ValkeyCoachStore(redis, clock=lambda: NOW)  # type: ignore[arg-type]


async def test_answer_round_trip_with_30_day_ttl() -> None:
    redis = FakeRedis()
    await store(redis).put_answer("coach:v1:abc", '[{"text":"x"}]')
    assert await store(redis).get_answer("coach:v1:abc") == '[{"text":"x"}]'
    assert await store(redis).get_answer("coach:v1:other") is None
    assert redis.ttl["coach:v1:abc"] == CACHE_TTL_SECONDS == 30 * 86_400


async def test_usage_is_zero_on_a_new_day() -> None:
    assert await store(FakeRedis()).usage(USER) == Usage(0, 0, 0)


async def test_charge_counts_the_user_and_the_day() -> None:
    redis = FakeRedis()
    await store(redis).charge(USER, 321)
    await store(redis).charge(USER, 100)
    assert await store(redis).usage(USER) == Usage(2, 421, 2)
    assert set(redis.values) == {USER_KEY, TOKENS_KEY, REQUESTS_KEY}
    assert all(redis.ttl[k] == COUNTER_TTL_SECONDS for k in redis.values)


async def test_charge_without_a_user_counts_only_the_day() -> None:
    redis = FakeRedis()
    await store(redis).charge(None, 0)
    assert await store(redis).usage(USER) == Usage(0, 0, 1)
    assert USER_KEY not in redis.values


@pytest.mark.parametrize("method", ["get_answer", "put_answer", "usage", "charge"])
async def test_valkey_errors_raise_store_error(method: str) -> None:
    calls = {
        "get_answer": lambda s: s.get_answer("k"),
        "put_answer": lambda s: s.put_answer("k", "v"),
        "usage": lambda s: s.usage(USER),
        "charge": lambda s: s.charge(USER, 1),
    }
    with pytest.raises(StoreError):
        await calls[method](store(FakeRedis(down=True)))


async def test_unreadable_counter_raises_store_error() -> None:
    redis = FakeRedis()
    redis.values[TOKENS_KEY] = b"lots"
    with pytest.raises(StoreError):
        await store(redis).usage(USER)


async def test_dead_valkey_raises_store_error() -> None:
    real = connect(DEAD_VALKEY_URL)
    with pytest.raises(StoreError):
        await real.usage(USER)
    await real.close()
