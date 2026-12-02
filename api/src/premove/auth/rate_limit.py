"""Per-user request limit on signed-in routes (F5).

Each user gets `rate_limit_per_minute` requests per fixed UTC minute, counted in Valkey.
A fixed window lets up to twice the limit through across a minute edge. The limit caps
runaway clients. It is not a hard ceiling. A Valkey error lets requests through, and a
breaker then skips Valkey for `BREAKER_SECONDS`, so an outage costs one timeout, not one
per request. docs/reference/rate-limits.md lists every route's limits.
"""

import logging
import time
from collections.abc import Callable
from typing import Annotated, Protocol
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from redis.asyncio import Redis
from redis.exceptions import RedisError

from premove.auth.dependencies import CurrentUser
from premove.sessions.cache import valkey_client
from premove.settings import Settings, get_settings

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60
"""One fixed window. The key expires with it."""

BREAKER_SECONDS = 30.0
"""After a Valkey error, the limiter skips Valkey this long, then tries again."""


class RateLimiter(Protocol):
    """Counts a user's requests in the current minute."""

    async def hit(self, user_id: UUID) -> int | None:
        """Count one request. Return the count this minute, or None when unknown."""
        ...


def rate_key(user_id: UUID, now: float) -> str:
    """The Valkey key of the user's count in the epoch minute of `now`."""
    return f"rl:{user_id}:{int(now // WINDOW_SECONDS)}"


def retry_after(now: float) -> int:
    """Seconds to the next minute, from 1 to 60."""
    return WINDOW_SECONDS - int(now) % WINDOW_SECONDS


class ValkeyRateLimiter:
    """`RateLimiter` on Valkey with a breaker. Errors return None."""

    def __init__(
        self,
        client: Redis,
        wall: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        """Wrap `client`. `wall` names the minute. `monotonic` times the breaker."""
        self._client = client
        self._wall = wall
        self._monotonic = monotonic
        self._open_until: float | None = None

    async def hit(self, user_id: UUID) -> int | None:
        """INCR and EXPIRE in one round trip. None while the breaker is open or on error."""
        if self._open_until is not None:
            if self._monotonic() < self._open_until:
                return None
            self._open_until = None
        key = rate_key(user_id, self._wall())
        pipe = self._client.pipeline(transaction=False)
        pipe.incr(key)
        pipe.expire(key, WINDOW_SECONDS)
        try:
            count, _ = await pipe.execute()
        except (RedisError, OSError) as error:
            # One warning per open. Calls inside the breaker window never reach here.
            self._open_until = self._monotonic() + BREAKER_SECONDS
            logger.warning("Rate limiter skips Valkey for %.0f s: %s", BREAKER_SECONDS, error)
            return None
        return int(count)

    async def close(self) -> None:
        """Close the client's connections."""
        await self._client.aclose()


def connect(url: str) -> ValkeyRateLimiter:
    """A limiter on `url`. The client connects on first use, not here."""
    return ValkeyRateLimiter(valkey_client(url))


def get_rate_limiter(request: Request) -> RateLimiter:
    """The app's limiter. The lifespan in `main` builds it. Tests override this."""
    limiter: RateLimiter = request.app.state.rate_limiter
    return limiter


RateLimiterDep = Annotated[RateLimiter, Depends(get_rate_limiter)]


async def rate_limit(
    user: CurrentUser,
    limiter: RateLimiterDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """Count the request against the signed-in user.

    FastAPI caches `require_user` per request, so the session lookup still runs once.

    Raises:
        HTTPException: 429 with `Retry-After` above `rate_limit_per_minute`.
    """
    count = await limiter.hit(user.user_id)
    if count is not None and count > settings.rate_limit_per_minute:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many requests",
            headers={"Retry-After": str(retry_after(time.time()))},
        )
