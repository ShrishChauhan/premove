"""Constraints of `focus_offers` (design row D13). Each test breaks one field."""

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection
from test_schema_training import insert_user

pytestmark = pytest.mark.anyio

CHOSEN_AT = datetime(2026, 12, 15, 9, tzinfo=UTC)


async def insert_offer(db: AsyncConnection, user_id: UUID, **fields: Any) -> UUID:
    values = {
        "day": date(2026, 12, 15),
        "arm": "choice",
        "pick": "better_move",
        "other": "which_blunder",
        "reason": "In your last 3 games, 2 of your moves were blunders.",
        "chosen": None,
        "chosen_at": None,
    } | fields
    result = await db.execute(
        text(
            "INSERT INTO focus_offers (user_id, day, arm, pick, other, reason, chosen, chosen_at)"
            " VALUES (:user_id, :day, :arm, :pick, :other, :reason, :chosen, :chosen_at)"
            " RETURNING id"
        ),
        {"user_id": user_id, **values},
    )
    offer_id: UUID = result.scalar_one()
    return offer_id


async def test_a_choice_row_without_a_pick_is_stored(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    assert await insert_offer(db, user_id)


async def test_an_assigned_row_with_the_pick_is_stored(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    assert await insert_offer(
        db, user_id, arm="assigned", chosen="better_move", chosen_at=CHOSEN_AT
    )


async def test_arm_rejects_unknown(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_focus_offers_arm_known"):
        await insert_offer(db, user_id, arm="random")


async def test_pick_rejects_unknown(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_focus_offers_pick_known"):
        await insert_offer(db, user_id, pick="puzzle")


async def test_other_rejects_unknown(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_focus_offers_other_known"):
        await insert_offer(db, user_id, other="puzzle")


async def test_other_rejects_the_pick(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_focus_offers_pick_not_other"):
        await insert_offer(db, user_id, other="better_move")


async def test_chosen_rejects_a_theme_not_offered(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_focus_offers_chosen_offered"):
        await insert_offer(db, user_id, chosen="conversion", chosen_at=CHOSEN_AT)


async def test_assigned_rejects_no_choice(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_focus_offers_assigned_is_pick"):
        await insert_offer(db, user_id, arm="assigned")


async def test_chosen_needs_its_time(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_focus_offers_chosen_with_time"):
        await insert_offer(db, user_id, chosen="which_blunder")


async def test_one_offer_per_user_and_day(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_offer(db, user_id)

    with pytest.raises(IntegrityError, match="uq_focus_offers_user_id_day"):
        await insert_offer(db, user_id)


async def test_deleting_a_user_deletes_their_offers(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_offer(db, user_id)

    await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})

    count = await db.execute(
        text("SELECT count(*) FROM focus_offers WHERE user_id = :id"), {"id": user_id}
    )
    assert count.scalar_one() == 0
