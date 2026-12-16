"""Constraints of `reminder_choices` (design row D14). Each test breaks one field."""

from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection
from test_schema_training import insert_user

pytestmark = pytest.mark.anyio


async def insert_choice(db: AsyncConnection, user_id: UUID, choice: str, source: str) -> None:
    await db.execute(
        text(
            "INSERT INTO reminder_choices (user_id, choice, source)"
            " VALUES (:user_id, :choice, :source)"
        ),
        {"user_id": user_id, "choice": choice, "source": source},
    )


@pytest.mark.parametrize(
    ("choice", "source"),
    [("off", "fade"), ("keep", "fade"), ("off", "control"), ("on", "control")],
)
async def test_each_offered_choice_is_stored(db: AsyncConnection, choice: str, source: str) -> None:
    await insert_choice(db, await insert_user(db), choice, source)


async def test_choice_rejects_unknown(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_reminder_choices_choice_known"):
        await insert_choice(db, user_id, "snooze", "control")


async def test_source_rejects_unknown(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_reminder_choices_source_known"):
        await insert_choice(db, user_id, "off", "email")


@pytest.mark.parametrize(("choice", "source"), [("on", "fade"), ("keep", "control")])
async def test_choice_must_fit_its_source(db: AsyncConnection, choice: str, source: str) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_reminder_choices_source_offers_choice"):
        await insert_choice(db, user_id, choice, source)


async def test_deleting_a_user_deletes_their_choices(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_choice(db, user_id, "off", "control")

    await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})

    count = await db.execute(
        text("SELECT count(*) FROM reminder_choices WHERE user_id = :id"), {"id": user_id}
    )
    assert count.scalar_one() == 0
