"""SQLAlchemy engine helpers."""

from typing import Any

from premove.settings import Settings


def asyncpg_url(url: str) -> str:
    """Name the asyncpg driver in a Postgres URL.

    Settings hold a plain `postgresql://` URL for asyncpg. SQLAlchemy needs the driver named.
    """
    if url.startswith("postgresql://"):
        return "postgresql+asyncpg://" + url.removeprefix("postgresql://")
    return url


def engine_options(settings: Settings) -> dict[str, Any]:
    """Pool options for `create_async_engine`. The API and the worker both use them."""
    return {"pool_size": settings.db_pool_size, "max_overflow": settings.db_max_overflow}
