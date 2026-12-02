"""Public health check route: is the API up, can it reach Postgres."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Annotated, Literal

import asyncpg
from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel

from premove.settings import Settings, get_settings

logger = logging.getLogger(__name__)

router = APIRouter()


class HealthStatus(BaseModel):
    """Body of `GET /healthz`."""

    status: Literal["ok", "unavailable"]
    postgres: Literal["up", "down"]


async def check_postgres(url: str, timeout_s: float) -> bool:
    """Return True if Postgres at `url` answers `SELECT 1` inside `timeout_s`."""
    try:
        conn = await asyncpg.connect(url, timeout=timeout_s)
        try:
            await conn.fetchval("SELECT 1", timeout=timeout_s)
        finally:
            await conn.close()
    except (OSError, TimeoutError, asyncpg.PostgresError, asyncpg.InterfaceError) as exc:
        # Log the class name only. The message can contain the DSN.
        logger.warning("Postgres health check failed: %s", type(exc).__name__)
        return False
    return True


class HealthCache:
    """Keeps the last health check result for one process.

    A down result is kept too, so a flood during an outage opens one connection per window.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """Start empty. `clock` returns seconds. Tests pass a fake one."""
        self._clock = clock
        # Without the lock, parallel calls all see a stale result and each run the check.
        self._lock = asyncio.Lock()
        self._result: bool | None = None
        self._checked_at = 0.0

    async def get(self, ttl_s: float, check: Callable[[], Awaitable[bool]]) -> bool:
        """Return the cached result, or run `check` when it is older than `ttl_s`."""
        async with self._lock:
            if self._result is None or self._clock() - self._checked_at >= ttl_s:
                self._result = await check()
                self._checked_at = self._clock()
            return self._result


async def postgres_is_up(
    request: Request, settings: Annotated[Settings, Depends(get_settings)]
) -> bool:
    """Return the Postgres status, checked at most once per `healthz_cache_s`."""
    cache: HealthCache = request.app.state.health_cache
    return await cache.get(
        settings.healthz_cache_s,
        lambda: check_postgres(str(settings.database_url), settings.healthz_timeout_s),
    )


@router.get("/healthz", responses={503: {"model": HealthStatus}})
async def healthz(
    response: Response, postgres_up: Annotated[bool, Depends(postgres_is_up)]
) -> HealthStatus:
    """Report API and Postgres status. Answer 503 when Postgres is down."""
    if postgres_up:
        return HealthStatus(status="ok", postgres="up")
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthStatus(status="unavailable", postgres="down")
