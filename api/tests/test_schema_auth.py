import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

pytestmark = pytest.mark.anyio

TOKEN_HASH = hashlib.sha256(b"session").digest()


async def insert_user(db: AsyncConnection) -> UUID:
    result = await db.execute(text("INSERT INTO users DEFAULT VALUES RETURNING id"))
    user_id: UUID = result.scalar_one()
    return user_id


async def insert_auth_session(db: AsyncConnection, user_id: UUID, **overrides: Any) -> None:
    row = {
        "user_id": user_id,
        "token_hash": TOKEN_HASH,
        "expires_at": datetime.now(UTC) + timedelta(days=30),
    } | overrides
    await db.execute(
        text(
            "INSERT INTO auth_sessions (user_id, token_hash, expires_at)"
            " VALUES (:user_id, :token_hash, :expires_at)"
        ),
        row,
    )


async def insert_guest_upload(db: AsyncConnection, user_id: UUID, **overrides: Any) -> None:
    row = {"user_id": user_id, "client_id": uuid4(), "report": '{"username": "a"}'} | overrides
    await db.execute(
        text(
            "INSERT INTO guest_uploads (user_id, client_id, report)"
            " VALUES (:user_id, :client_id, CAST(:report AS jsonb))"
        ),
        row,
    )


async def count(db: AsyncConnection, table: str) -> int:
    result = await db.execute(text(f"SELECT count(*) FROM {table}"))
    return int(result.scalar_one())


async def test_auth_session_rejects_short_hash(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_auth_sessions_token_hash_sha256"):
        await insert_auth_session(db, user_id, token_hash=b"short")


async def test_auth_session_rejects_expiry_before_creation(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_auth_sessions_expires_after_created"):
        await insert_auth_session(db, user_id, expires_at=datetime.now(UTC) - timedelta(days=1))


async def test_auth_session_hash_is_unique(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_auth_session(db, user_id)

    with pytest.raises(IntegrityError, match="uq_auth_sessions_token_hash"):
        await insert_auth_session(db, user_id)


async def test_guest_upload_client_id_unique_per_user(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    client_id = uuid4()
    await insert_guest_upload(db, user_id, client_id=client_id)

    with pytest.raises(IntegrityError, match="uq_guest_uploads_user_id_client_id"):
        await insert_guest_upload(db, user_id, client_id=client_id)


async def test_guest_upload_report_must_be_object(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_guest_uploads_report_object"):
        await insert_guest_upload(db, user_id, report=json.dumps([1, 2]))


async def test_guest_upload_attempts_default_to_empty_array(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_guest_upload(db, user_id)

    result = await db.execute(text("SELECT attempts FROM guest_uploads"))

    assert result.scalar_one() == []


async def test_deleting_user_deletes_sessions_and_uploads(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_auth_session(db, user_id)
    await insert_guest_upload(db, user_id)

    await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})

    assert await count(db, "auth_sessions") == 0
    assert await count(db, "guest_uploads") == 0
