import asyncio
import json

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

# The revision before the session store. The backfill test inserts games there.
BEFORE_SESSION_STORE = "b7d2e41c9a05"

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
    "push_subscriptions",
    "concepts",
    "user_concepts",
    "user_focus",
    "focus_offers",
    "cue_reminders",
    "reminder_choices",
    "game_seams",
    "puzzle_keys",
    "retest_cards",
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


def export_body(white_rating: object, black_rating: object) -> str:
    players = {"white": {"rating": white_rating}, "black": {"rating": black_rating}}
    return json.dumps({"id": "x", "players": players})


# (color, export body, expected rating). Bad values read as missing, as in sync.
BACKFILL_CASES = [
    ("white", export_body(1500, 2100), 1500),
    ("black", export_body(1500, 2100), 2100),
    ("white", export_body("1500", 2100), None),
    ("white", export_body(1500.5, 2100), None),
    ("white", export_body(4001, 2100), None),
    ("white", export_body(99_999_999_999, 2100), None),
    ("white", json.dumps({"id": "x"}), None),
]


def test_migration_backfills_game_ratings(migrated_db: str) -> None:
    config = alembic_config(migrated_db)
    command.downgrade(config, BEFORE_SESSION_STORE)

    async def insert() -> None:
        conn = await asyncpg.connect(migrated_db)
        try:
            user_id = await conn.fetchval("INSERT INTO users DEFAULT VALUES RETURNING id")
            account_id = await conn.fetchval(
                "INSERT INTO linked_accounts (user_id, provider, provider_user_id, username)"
                " VALUES ($1, 'lichess', 'backfill', 'backfill') RETURNING id",
                user_id,
            )
            for index, (color, body, _) in enumerate(BACKFILL_CASES):
                key = f"lichess/backfill{index}"
                await conn.execute(
                    "INSERT INTO game_exports (key, body) VALUES ($1, $2)", key, body
                )
                await conn.execute(
                    "INSERT INTO games (linked_account_id, provider_game_id, played_at, speed,"
                    " color, result, game_key) VALUES ($1, $2, now(), 'blitz', $3, 'win', $4)",
                    account_id,
                    f"backfill{index}",
                    color,
                    key,
                )
        finally:
            await conn.close()

    async def ratings_and_clean_up() -> list[int | None]:
        conn = await asyncpg.connect(migrated_db)
        try:
            rows = await conn.fetch(
                "SELECT rating FROM games WHERE provider_game_id LIKE 'backfill%'"
                " ORDER BY length(provider_game_id), provider_game_id"
            )
            await conn.execute(
                "DELETE FROM users WHERE id IN"
                " (SELECT user_id FROM linked_accounts WHERE provider_user_id = 'backfill')"
            )
            await conn.execute("DELETE FROM game_exports WHERE key LIKE 'lichess/backfill%'")
        finally:
            await conn.close()
        return [row["rating"] for row in rows]

    asyncio.run(insert())
    command.upgrade(config, "head")

    assert asyncio.run(ratings_and_clean_up()) == [case[2] for case in BACKFILL_CASES]


# The revision before guest sessions. Its unique allows one session per user and day.
BEFORE_GUEST_SESSIONS = "d8e5a3f17c42"


def test_downgrade_deletes_guest_sessions_and_keeps_daily_ones(migrated_db: str) -> None:
    config = alembic_config(migrated_db)

    async def insert() -> None:
        conn = await asyncpg.connect(migrated_db)
        try:
            user_id = await conn.fetchval(
                "INSERT INTO users (display_name) VALUES ('guest-downgrade') RETURNING id"
            )
            upload_id = await conn.fetchval(
                "INSERT INTO guest_uploads (user_id, client_id, report)"
                " VALUES ($1, gen_random_uuid(), '{}') RETURNING id",
                user_id,
            )
            for status, guest in (("scheduled", None), ("completed", upload_id)):
                await conn.execute(
                    "INSERT INTO sessions (user_id, scheduled_for, status, item_ids, item_roles,"
                    " completed_at, guest_upload_id) VALUES ($1, '2026-12-01', $2,"
                    " ARRAY[gen_random_uuid()], ARRAY['core'],"
                    " CASE WHEN $2 = 'completed' THEN now() END, $3)",
                    user_id,
                    status,
                    guest,
                )
        finally:
            await conn.close()

    async def statuses_and_clean_up() -> list[str]:
        conn = await asyncpg.connect(migrated_db)
        try:
            rows = await conn.fetch(
                "SELECT s.status FROM sessions s JOIN users u ON u.id = s.user_id"
                " WHERE u.display_name = 'guest-downgrade'"
            )
            await conn.execute("DELETE FROM users WHERE display_name = 'guest-downgrade'")
        finally:
            await conn.close()
        return [row["status"] for row in rows]

    asyncio.run(insert())
    try:
        command.downgrade(config, BEFORE_GUEST_SESSIONS)
        assert asyncio.run(statuses_and_clean_up()) == ["scheduled"]
    finally:
        command.upgrade(config, "head")
