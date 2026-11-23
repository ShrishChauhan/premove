import asyncio

import asyncpg
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from conftest import alembic_config, check_test_database
from sqlalchemy import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from premove.db.engine import asyncpg_url
from premove.db.models import Base

TABLES = {
    "users",
    "auth_tokens",
    "linked_accounts",
    "games",
    "move_analysis",
    "eval_cache",
    "items",
    "plans",
    "training_settings",
    "sessions",
    "attempts",
    "skill_mastery",
    "events",
    "auth_sessions",
    "guest_uploads",
    "game_exports",
    "lichess_puzzles",
}


def table_names(url: str) -> set[str]:
    async def fetch() -> set[str]:
        conn = await asyncpg.connect(url)
        try:
            rows = await conn.fetch(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
            )
        finally:
            await conn.close()
        return {row["table_name"] for row in rows}

    return asyncio.run(fetch())


def test_guard_rejects_name_without_test_suffix() -> None:
    with pytest.raises(RuntimeError, match="must end in _test"):
        check_test_database("postgresql://u:p@localhost/premove", "postgresql://u:p@localhost/x")


def test_guard_rejects_dev_database() -> None:
    url = "postgresql://u:p@localhost/premove_test"

    with pytest.raises(RuntimeError, match="both name"):
        check_test_database(url, url)


def test_upgrade_downgrade_round_trip(migrated_db: str) -> None:
    config = alembic_config(migrated_db)

    command.downgrade(config, "base")
    assert table_names(migrated_db) == {"alembic_version"}

    command.upgrade(config, "head")
    assert table_names(migrated_db) == TABLES | {"alembic_version"}


def test_models_match_migration(migrated_db: str) -> None:
    def diff(conn: Connection) -> list[object]:
        return list(compare_metadata(MigrationContext.configure(conn), Base.metadata))

    async def run() -> list[object]:
        engine = create_async_engine(asyncpg_url(migrated_db), poolclass=NullPool)
        try:
            async with engine.connect() as conn:
                return await conn.run_sync(diff)
        finally:
            await engine.dispose()

    assert asyncio.run(run()) == []
