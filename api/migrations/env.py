"""Alembic environment: run migrations on the async engine, or print the SQL."""

import asyncio

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from premove.db.engine import asyncpg_url
from premove.db.models import Base
from premove.settings import get_settings

config = context.config
target_metadata = Base.metadata


def database_url() -> str:
    """Return the asyncpg URL to migrate.

    Tests pass the test database in `config.attributes`. The CLI uses `DATABASE_URL` from `.env`.
    """
    url = config.attributes.get("database_url") or str(get_settings().database_url)
    return asyncpg_url(url)


def run_migrations_offline() -> None:
    """Print the migration SQL without a connection, for `alembic upgrade head --sql`."""
    context.configure(
        url=database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Run the migrations on an open connection."""
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Open an async engine and run the migrations on it."""
    engine = create_async_engine(database_url(), poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_async_migrations())
