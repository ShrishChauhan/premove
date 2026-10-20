def asyncpg_url(url: str) -> str:
    # Settings hold a plain postgresql:// URL for asyncpg. SQLAlchemy needs the driver named.
    if url.startswith("postgresql://"):
        return "postgresql+asyncpg://" + url.removeprefix("postgresql://")
    return url
