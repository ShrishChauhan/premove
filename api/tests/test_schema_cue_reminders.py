"""Constraints of `cue_reminders` (design row D7). Each test breaks one field."""

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection
from test_schema_training import insert_user

pytestmark = pytest.mark.anyio

CUE_AT = datetime(2026, 12, 16, 14, tzinfo=UTC)


async def insert_reminder(db: AsyncConnection, user_id: UUID, **fields: Any) -> UUID:
    values = {
        "day": date(2026, 12, 16),
        "arm": "send",
        "message": "plain",
        "body": "Today's session is ready",
        "cue_at": CUE_AT,
        "opted_out_at": None,
    } | fields
    result = await db.execute(
        text(
            "INSERT INTO cue_reminders (user_id, day, arm, message, body, cue_at, opted_out_at)"
            " VALUES (:user_id, :day, :arm, :message, :body, :cue_at, :opted_out_at)"
            " RETURNING id"
        ),
        {"user_id": user_id, **values},
    )
    reminder_id: UUID = result.scalar_one()
    return reminder_id


@pytest.mark.parametrize("arm", ["send", "hold"])
async def test_both_arms_are_stored(db: AsyncConnection, arm: str) -> None:
    assert await insert_reminder(db, await insert_user(db), arm=arm)


async def test_a_send_row_stores_its_opt_out(db: AsyncConnection) -> None:
    assert await insert_reminder(db, await insert_user(db), opted_out_at=CUE_AT)


async def test_arm_rejects_unknown(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_cue_reminders_arm_known"):
        await insert_reminder(db, user_id, arm="maybe")


async def test_message_rejects_unknown(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_cue_reminders_message_known"):
        await insert_reminder(db, user_id, message="streak")


async def test_a_hold_row_rejects_an_opt_out(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_cue_reminders_opt_out_after_send"):
        await insert_reminder(db, user_id, arm="hold", opted_out_at=CUE_AT)


async def test_one_reminder_per_user_and_day(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_reminder(db, user_id)

    with pytest.raises(IntegrityError, match="uq_cue_reminders_user_id_day"):
        await insert_reminder(db, user_id, arm="hold")


async def test_deleting_a_user_deletes_their_reminders(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_reminder(db, user_id)

    await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})

    count = await db.execute(
        text("SELECT count(*) FROM cue_reminders WHERE user_id = :id"), {"id": user_id}
    )
    assert count.scalar_one() == 0
