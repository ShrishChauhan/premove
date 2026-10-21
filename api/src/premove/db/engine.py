"""SQLAlchemy engine helpers."""


def asyncpg_url(url: str) -> str:
    """Name the asyncpg driver in a Postgres URL.

    Settings hold a plain `postgresql://` URL for asyncpg. SQLAlchemy needs the driver named.
    """
    if url.startswith("postgresql://"):
        return "postgresql+asyncpg://" + url.removeprefix("postgresql://")
    return url
