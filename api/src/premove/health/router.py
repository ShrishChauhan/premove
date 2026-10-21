"""Public health check route: is the API up, can it reach Postgres."""

import logging
from typing import Annotated, Literal

import asyncpg
from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from premove.settings import Settings, get_settings

logger = logging.getLogger(__name__)

router = APIRouter()


class HealthStatus(BaseModel):
    """Body of `GET /healthz`."""

    status: Literal["ok", "unavailable"]
    postgres: Literal["up", "down"]


async def postgres_is_up(settings: Annotated[Settings, Depends(get_settings)]) -> bool:
    """Return True if Postgres answers `SELECT 1` inside the health check timeout."""
    try:
        conn = await asyncpg.connect(str(settings.database_url), timeout=settings.healthz_timeout_s)
        try:
            await conn.fetchval("SELECT 1", timeout=settings.healthz_timeout_s)
        finally:
            await conn.close()
    except (OSError, TimeoutError, asyncpg.PostgresError, asyncpg.InterfaceError) as exc:
        # Log the class name only. The message can contain the DSN.
        logger.warning("Postgres health check failed: %s", type(exc).__name__)
        return False
    return True


@router.get("/healthz", responses={503: {"model": HealthStatus}})
async def healthz(
    response: Response, postgres_up: Annotated[bool, Depends(postgres_is_up)]
) -> HealthStatus:
    """Report API and Postgres status. Answer 503 when Postgres is down."""
    if postgres_up:
        return HealthStatus(status="ok", postgres="up")
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthStatus(status="unavailable", postgres="down")
