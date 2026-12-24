"""A guest upload, a game import and an account deletion of one user at the same time.

Each request runs on its own connection and commits, so these tests skip the shared rollback
connection and delete their user at the end.
"""

import asyncio
from collections.abc import AsyncIterator, Coroutine
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine
from test_games_import import game
from test_guest_upload import attempt

from premove.auth.sessions import SessionUser
from premove.db.engine import asyncpg_url
from premove.games.imports import upload_lines
from premove.games.schemas import ImportUpload
from premove.privacy.store import delete_user
from premove.profile.router import GuestUploadIn, guest_upload

pytestmark = pytest.mark.anyio

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
GAME = "AbCd1234"


@pytest.fixture
async def engine(migrated_db: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(asyncpg_url(migrated_db))
    yield engine
    await engine.dispose()


@pytest.fixture
async def user(engine: AsyncEngine) -> AsyncIterator[SessionUser]:
    async with engine.begin() as conn:
        user_id: UUID = (
            await conn.execute(text("INSERT INTO users DEFAULT VALUES RETURNING id"))
        ).scalar_one()
        await conn.execute(
            text(
                "INSERT INTO linked_accounts (user_id, provider, provider_user_id, username)"
                " VALUES (:id, 'lichess', 'magnus', 'Magnus')"
            ),
            {"id": user_id},
        )
    yield SessionUser(
        session_id=uuid4(),
        user_id=user_id,
        expires_at=NOW,
        display_name=None,
        lichess_username="Magnus",
        email=None,
    )
    async with engine.begin() as conn:
        await conn.execute(text("DELETE FROM items"))
        # game_exports has no foreign key, so the user delete leaves its rows.
        await conn.execute(text("DELETE FROM game_exports"))
        await conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})


def import_game(conn: AsyncConnection, user: SessionUser) -> Coroutine[Any, Any, Any]:
    return upload_lines(ImportUpload(lines=[game(GAME)]), user, conn, NOW)


def upload_guest(conn: AsyncConnection, user: SessionUser) -> Coroutine[Any, Any, Any]:
    body = {"client_id": str(uuid4()), "report": {"username": "magnus"}, "attempts": [attempt()]}
    return guest_upload(GuestUploadIn.model_validate(body), user, conn, Response())


async def until_blocked(task: asyncio.Task[Any]) -> None:
    """Gives the task time to finish or to reach a row lock another connection holds."""
    await asyncio.wait({task}, timeout=0.5)


@pytest.mark.parametrize("order", [(import_game, upload_guest), (upload_guest, import_game)])
async def test_the_second_request_converts_when_both_run_at_once(
    engine: AsyncEngine, user: SessionUser, order: tuple[Any, Any]
) -> None:
    first, second = order
    async with engine.connect() as one, engine.connect() as two:
        await first(one, user)
        task = asyncio.create_task(second(two, user))
        await until_blocked(task)
        await one.commit()
        await task
        await two.commit()

    async with engine.connect() as conn:
        made = await conn.scalar(
            text("SELECT count(*) FROM sessions WHERE user_id = :id"), {"id": user.user_id}
        )
    assert made == 1


async def test_an_import_waits_for_the_user_before_it_locks_the_account(
    engine: AsyncEngine, user: SessionUser
) -> None:
    async with engine.connect() as deletion, engine.connect() as conn:
        # The deletion takes the user row first, then the linked account by cascade.
        await deletion.execute(
            text("SELECT id FROM users WHERE id = :id FOR UPDATE"), {"id": user.user_id}
        )
        task = asyncio.create_task(import_game(conn, user))
        await until_blocked(task)
        # NOWAIT fails when the import holds the account while it waits for the user.
        await deletion.execute(
            text("SELECT id FROM linked_accounts WHERE user_id = :id FOR UPDATE NOWAIT"),
            {"id": user.user_id},
        )
        await delete_user(deletion, user.user_id)
        await deletion.commit()
        with pytest.raises(HTTPException) as error:
            await task
    assert error.value.status_code == 404


async def test_a_deletion_waits_for_a_running_import(
    engine: AsyncEngine, user: SessionUser
) -> None:
    async with engine.connect() as conn, engine.connect() as deletion:
        await import_game(conn, user)
        task = asyncio.create_task(delete_user(deletion, user.user_id))
        await until_blocked(task)
        assert not task.done()
        await conn.commit()
        await task
        await deletion.commit()

    async with engine.connect() as check:
        assert await check.scalar(text("SELECT count(*) FROM users")) == 0
