"""Constraints of `user_focus`. Each test breaks one field."""

from datetime import date
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection
from test_schema_training import insert_user

pytestmark = pytest.mark.anyio


async def insert_focus(db: AsyncConnection, user_id: UUID, **fields: Any) -> UUID:
    values = {
        "focus": "conversion",
        "source": "proposed",
        "misses": 3,
        "starts_on": date(2026, 12, 1),
        "ends_on": date(2026, 12, 7),
    } | fields
    result = await db.execute(
        text(
            "INSERT INTO user_focus (user_id, focus, source, misses, starts_on, ends_on)"
            " VALUES (:user_id, :focus, :source, :misses, :starts_on, :ends_on) RETURNING id"
        ),
        {"user_id": user_id, **values},
    )
    focus_id: UUID = result.scalar_one()
    return focus_id


async def test_a_valid_row_is_stored(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    assert await insert_focus(db, user_id)


async def test_focus_rejects_unknown(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_user_focus_focus_known"):
        await insert_focus(db, user_id, focus="puzzle")


async def test_source_rejects_unknown(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_user_focus_source_known"):
        await insert_focus(db, user_id, source="coach")


async def test_misses_rejects_negative(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_user_focus_misses_not_negative"):
        await insert_focus(db, user_id, misses=-1)


async def test_ends_on_rejects_a_day_before_starts_on(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_user_focus_ends_after_starts"):
        await insert_focus(db, user_id, ends_on=date(2026, 11, 30))


async def test_deleting_a_user_deletes_their_focus(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_focus(db, user_id)

    await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})

    count = await db.execute(
        text("SELECT count(*) FROM user_focus WHERE user_id = :id"), {"id": user_id}
    )
    assert count.scalar_one() == 0
