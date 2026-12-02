"""Valkey cache of today's session (D4 part 3b-2).

The saved row stays the source of truth. An entry lives for a day. A Valkey error logs a
warning and counts as a miss, so an outage never fails the route. Writes that change the
answer drop the entry: an analysis upload, a training settings change, a session start
and a session complete.
"""

import logging
from typing import Annotated, Protocol
from uuid import UUID

from fastapi import Depends, Request
from pydantic import ValidationError
from redis.asyncio import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry

from premove.sessions.schemas import TodayEntry

logger = logging.getLogger(__name__)

TTL_SECONDS = 86_400
"""One day. A day change is caught on read, so the TTL only clears old keys."""

TIMEOUT_SECONDS = 0.5
"""A slow Valkey costs at most this per call before the route reads the database."""


class TodayCache(Protocol):
    """Stores one `TodayEntry` per user."""

    async def get(self, user_id: UUID) -> TodayEntry | None:
        """The user's entry, or None on a miss."""
        ...

    async def put(self, user_id: UUID, entry: TodayEntry) -> None:
        """Stores the entry for a day."""
        ...

    async def drop(self, user_id: UUID) -> None:
        """Removes the user's entry."""
        ...


def cache_key(user_id: UUID) -> str:
    """The Valkey key of the user's entry."""
    return f"session-today:{user_id}"


class ValkeyTodayCache:
    """`TodayCache` on Valkey through redis-py. Errors count as misses."""

    def __init__(self, client: Redis) -> None:
        """Wraps `client`. Build it with `connect` for the short timeouts."""
        self._client = client

    async def get(self, user_id: UUID) -> TodayEntry | None:
        """The user's entry, or None on a miss, a Valkey error or an unreadable value."""
        try:
            value = await self._client.get(cache_key(user_id))
            return None if value is None else TodayEntry.model_validate_json(value)
        except (RedisError, OSError, ValidationError) as error:
            logger.warning("Today cache get failed: %s", error)
            return None

    async def put(self, user_id: UUID, entry: TodayEntry) -> None:
        """Stores the entry for `TTL_SECONDS`. A Valkey error only logs."""
        try:
            await self._client.set(cache_key(user_id), entry.model_dump_json(), ex=TTL_SECONDS)
        except (RedisError, OSError) as error:
            logger.warning("Today cache put failed: %s", error)

    async def drop(self, user_id: UUID) -> None:
        """Removes the user's entry. A Valkey error only logs."""
        try:
            await self._client.delete(cache_key(user_id))
        except (RedisError, OSError) as error:
            logger.warning("Today cache drop failed: %s", error)

    async def close(self) -> None:
        """Closes the client's connections."""
        await self._client.aclose()


def valkey_client(url: str) -> Redis:
    """A client on `url` with one try and a short timeout. It connects on first use.

    A down Valkey must not slow a route. The rate limiter shares this builder.
    """
    return Redis.from_url(
        url,
        socket_connect_timeout=TIMEOUT_SECONDS,
        socket_timeout=TIMEOUT_SECONDS,
        retry=Retry(NoBackoff(), 0),
    )


def connect(url: str) -> ValkeyTodayCache:
    """A cache on `url`. The client connects on first use, not here."""
    return ValkeyTodayCache(valkey_client(url))


def get_today_cache(request: Request) -> TodayCache:
    """The app's cache. The lifespan in `main` builds it. Tests override this."""
    cache: TodayCache = request.app.state.today_cache
    return cache


TodayCacheDep = Annotated[TodayCache, Depends(get_today_cache)]
