"""Constraints of `concepts` and `user_concepts`. Each test breaks one field."""

from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection
from test_schema_training import insert_item, insert_user

pytestmark = pytest.mark.anyio


async def unlock(
    db: AsyncConnection, user_id: UUID, key: str = "fork", item_id: UUID | None = None
) -> None:
    await db.execute(
        text(
            "INSERT INTO user_concepts (user_id, concept_key, item_id)"
            " VALUES (:user_id, :key, :item_id)"
        ),
        {"user_id": user_id, "key": key, "item_id": item_id},
    )


async def unlocked(db: AsyncConnection, user_id: UUID) -> list[tuple[str, UUID | None]]:
    result = await db.execute(
        text("SELECT concept_key, item_id FROM user_concepts WHERE user_id = :id"),
        {"id": user_id},
    )
    return [(row.concept_key, row.item_id) for row in result]


async def test_concept_category_rejects_unknown(db: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="ck_concepts_category_known"):
        await db.execute(
            text(
                "INSERT INTO concepts (key, category, title, summary, source)"
                " VALUES ('x', 'openings', 'X', 'X.', 'principle')"
            )
        )


async def test_concept_key_is_unique(db: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="pk_concepts"):
        await db.execute(
            text(
                "INSERT INTO concepts (key, category, title, summary, source)"
                " VALUES ('fork', 'tactics', 'X', 'X.', 'principle')"
            )
        )


async def test_a_user_meets_a_card_once(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await unlock(db, user_id)

    with pytest.raises(IntegrityError, match="pk_user_concepts"):
        await unlock(db, user_id)


async def test_an_unlock_needs_a_known_card(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="fk_user_concepts_concept_key_concepts"):
        await unlock(db, user_id, key="no-such-card")


async def test_deleting_a_user_deletes_their_cards(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await unlock(db, user_id)

    await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})

    assert await unlocked(db, user_id) == []


async def test_deleting_the_item_keeps_the_card(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    item_id = await insert_item(db)
    await unlock(db, user_id, item_id=item_id)

    await db.execute(text("DELETE FROM items WHERE id = :id"), {"id": item_id})

    assert await unlocked(db, user_id) == [("fork", None)]
