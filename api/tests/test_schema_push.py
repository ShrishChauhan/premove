from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

pytestmark = pytest.mark.anyio

ENDPOINT = "https://fcm.googleapis.com/fcm/send/abc"


async def insert_user(db: AsyncConnection) -> UUID:
    result = await db.execute(text("INSERT INTO users DEFAULT VALUES RETURNING id"))
    user_id: UUID = result.scalar_one()
    return user_id


async def insert_subscription(db: AsyncConnection, user_id: UUID, endpoint: str = ENDPOINT) -> None:
    await db.execute(
        text(
            "INSERT INTO push_subscriptions (user_id, endpoint, p256dh, auth)"
            " VALUES (:user_id, :endpoint, 'key', 'secret')"
        ),
        {"user_id": user_id, "endpoint": endpoint},
    )


async def count(db: AsyncConnection) -> int:
    return int((await db.execute(text("SELECT count(*) FROM push_subscriptions"))).scalar_one())


async def test_valid_row_is_stored_with_no_cue_day(db: AsyncConnection) -> None:
    await insert_subscription(db, await insert_user(db))

    result = await db.execute(text("SELECT last_cue_on FROM push_subscriptions"))

    assert result.scalar_one() is None


async def test_endpoint_is_unique(db: AsyncConnection) -> None:
    await insert_subscription(db, await insert_user(db))

    with pytest.raises(IntegrityError, match="uq_push_subscriptions_endpoint"):
        await insert_subscription(db, await insert_user(db))


async def test_http_endpoint_fails(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_push_subscriptions_endpoint_https"):
        await insert_subscription(db, user_id, "http://fcm.googleapis.com/fcm/send/abc")


async def test_deleting_the_user_deletes_the_row(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_subscription(db, user_id)

    await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})

    assert await count(db) == 0
