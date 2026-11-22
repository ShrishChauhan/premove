from datetime import time
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

pytestmark = pytest.mark.anyio


async def insert_user(db: AsyncConnection) -> UUID:
    result = await db.execute(text("INSERT INTO users DEFAULT VALUES RETURNING id"))
    user_id: UUID = result.scalar_one()
    return user_id


async def insert_settings(db: AsyncConnection, user_id: UUID, **overrides: Any) -> None:
    row = {
        "user_id": user_id,
        "cue_time": time(19, 30),
        "session_minutes": 10,
        "weekly_target": 4,
    } | overrides
    await db.execute(
        text(
            "INSERT INTO training_settings (user_id, cue_time, session_minutes, weekly_target)"
            " VALUES (:user_id, :cue_time, :session_minutes, :weekly_target)"
        ),
        row,
    )


async def count(db: AsyncConnection) -> int:
    return int((await db.execute(text("SELECT count(*) FROM training_settings"))).scalar_one())


async def test_valid_row_is_stored(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    await insert_settings(db, user_id)

    assert await count(db) == 1


@pytest.mark.parametrize("minutes", [5, 10])
async def test_session_length_is_5_or_10(db: AsyncConnection, minutes: int) -> None:
    await insert_settings(db, await insert_user(db), session_minutes=minutes)

    assert await count(db) == 1


async def test_other_session_length_fails(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_training_settings_session_minutes_known"):
        await insert_settings(db, user_id, session_minutes=7)


@pytest.mark.parametrize("target", [0, 8])
async def test_weekly_target_outside_1_to_7_fails(db: AsyncConnection, target: int) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_training_settings_weekly_target_range"):
        await insert_settings(db, user_id, weekly_target=target)


async def test_one_row_per_user(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_settings(db, user_id)

    with pytest.raises(IntegrityError, match="pk_training_settings"):
        await insert_settings(db, user_id)


async def test_deleting_the_user_deletes_the_row(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_settings(db, user_id)

    await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})

    assert await count(db) == 0
