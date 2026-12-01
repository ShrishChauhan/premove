"""Valkey store of the coach gateway: checked answers and the daily budget counters.

Every Valkey error becomes `StoreError`. The gateway decides what it means: a miss for the
cache, a template answer for the budget. Counter keys carry the UTC date, so a new day starts
at zero. The TTLs only clear old keys.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from redis.asyncio import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from premove.coach.gateway import CoachStore, StoreError, Usage

CACHE_TTL_SECONDS = 30 * 86_400
"""A checked answer lives 30 days."""
COUNTER_TTL_SECONDS = 2 * 86_400
"""Two days, so a counter outlives its UTC day in every timezone."""
TIMEOUT_SECONDS = 0.5
"""A slow Valkey costs at most this per call before the gateway answers with the template."""


def _now() -> datetime:
    return datetime.now(UTC)


class ValkeyCoachStore:
    """`CoachStore` on Valkey through redis-py."""

    def __init__(self, client: Redis, clock: Callable[[], datetime] = _now) -> None:
        """Wraps `client`. Build it with `connect` for the short timeouts."""
        self._client = client
        self._clock = clock

    def _keys(self, user_id: UUID) -> tuple[str, str, str]:
        day = self._clock().astimezone(UTC).date().isoformat()
        return f"coach:user:{user_id}:{day}", f"coach:tokens:{day}", f"coach:requests:{day}"

    async def get_answer(self, key: str) -> str | None:
        """The cached answer, or None on a miss."""
        try:
            value = await self._client.get(key)
        except (RedisError, OSError) as err:
            raise StoreError(f"Coach cache get failed: {err}") from err
        if value is None or isinstance(value, str):
            return value
        return value.decode()

    async def put_answer(self, key: str, value: str) -> None:
        """Caches the answer for `CACHE_TTL_SECONDS`."""
        try:
            await self._client.set(key, value, ex=CACHE_TTL_SECONDS)
        except (RedisError, OSError) as err:
            raise StoreError(f"Coach cache put failed: {err}") from err

    async def usage(self, user_id: UUID) -> Usage:
        """Today's counters. A missing key counts as zero."""
        try:
            values = await self._client.mget(list(self._keys(user_id)))
            user, tokens, requests = (0 if v is None else int(v) for v in values)
        except (RedisError, OSError, ValueError) as err:
            raise StoreError(f"Coach budget read failed: {err}") from err
        return Usage(user, tokens, requests)

    async def charge(self, user_id: UUID | None, tokens: int) -> None:
        """Counts one call and its tokens for the day, and one answer for the user if given."""
        user_key, tokens_key, requests_key = self._keys(user_id or UUID(int=0))
        counts = [(tokens_key, tokens), (requests_key, 1)]
        if user_id is not None:
            counts.append((user_key, 1))
        try:
            async with self._client.pipeline(transaction=True) as pipe:
                for key, amount in counts:
                    pipe.incrby(key, amount)
                    pipe.expire(key, COUNTER_TTL_SECONDS)
                await pipe.execute()
        except (RedisError, OSError) as err:
            raise StoreError(f"Coach budget charge failed: {err}") from err

    async def close(self) -> None:
        """Closes the client's connections."""
        await self._client.aclose()


def connect(url: str) -> ValkeyCoachStore:
    """A store on `url`. The client connects on first use, not here.

    One try with a short timeout: a down Valkey must not slow the route.
    """
    client = Redis.from_url(
        url,
        socket_connect_timeout=TIMEOUT_SECONDS,
        socket_timeout=TIMEOUT_SECONDS,
        retry=Retry(NoBackoff(), 0),
    )
    return ValkeyCoachStore(client)


def get_coach_store(request: Request) -> CoachStore:
    """The app's store. The lifespan in `main` builds it. Tests override this."""
    store: CoachStore = request.app.state.coach_store
    return store


CoachStoreDep = Annotated[CoachStore, Depends(get_coach_store)]
