import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

pytestmark = pytest.mark.anyio

TOKEN_HASH = hashlib.sha256(b"token").digest()


async def insert_user(db: AsyncConnection, email: str | None = None) -> UUID:
    result = await db.execute(
        text("INSERT INTO users (email) VALUES (:email) RETURNING id"), {"email": email}
    )
    user_id: UUID = result.scalar_one()
    return user_id


async def insert_auth_token(db: AsyncConnection, **overrides: Any) -> None:
    row = {
        "email": "a@example.com",
        "token_hash": TOKEN_HASH,
        "purpose": "sign_in",
        "expires_at": datetime.now(UTC) + timedelta(minutes=15),
    } | overrides
    await db.execute(
        text(
            "INSERT INTO auth_tokens (email, token_hash, purpose, expires_at)"
            " VALUES (:email, :token_hash, :purpose, :expires_at)"
        ),
        row,
    )


async def insert_linked_account(
    db: AsyncConnection, user_id: UUID, provider: str = "lichess", provider_user_id: str = "magnus"
) -> None:
    await db.execute(
        text(
            "INSERT INTO linked_accounts (user_id, provider, provider_user_id, username)"
            " VALUES (:user_id, :provider, :provider_user_id, :username)"
        ),
        {
            "user_id": user_id,
            "provider": provider,
            "provider_user_id": provider_user_id,
            "username": provider_user_id,
        },
    )


async def test_user_age_confirmed_at_defaults_to_null(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    query = text("SELECT age_confirmed_at FROM users WHERE id = :id")
    assert (await db.execute(query, {"id": user_id})).scalar_one() is None


async def test_user_id_is_uuidv7(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    assert user_id.version == 7


async def test_user_created_at_defaults_to_now(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    result = await db.execute(
        text("SELECT created_at, now() FROM users WHERE id = :id"), {"id": user_id}
    )
    created_at, now = result.one()

    assert created_at == now


async def test_user_email_must_be_lowercase(db: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="ck_users_email_lowercase"):
        await insert_user(db, "A@example.com")


async def test_user_email_is_unique(db: AsyncConnection) -> None:
    await insert_user(db, "a@example.com")

    with pytest.raises(IntegrityError, match="uq_users_email"):
        await insert_user(db, "a@example.com")


async def test_users_without_email_are_allowed(db: AsyncConnection) -> None:
    first = await insert_user(db)
    second = await insert_user(db)

    assert first != second


async def insert_google_user(db: AsyncConnection, google_sub: str) -> UUID:
    result = await db.execute(
        text("INSERT INTO users (google_sub) VALUES (:sub) RETURNING id"), {"sub": google_sub}
    )
    user_id: UUID = result.scalar_one()
    return user_id


async def test_user_google_sub_defaults_to_null(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    query = text("SELECT google_sub FROM users WHERE id = :id")
    assert (await db.execute(query, {"id": user_id})).scalar_one() is None


async def test_user_google_sub_is_unique(db: AsyncConnection) -> None:
    await insert_google_user(db, "1234567890")

    with pytest.raises(IntegrityError, match="uq_users_google_sub"):
        await insert_google_user(db, "1234567890")


async def test_auth_token_hash_must_be_32_bytes(db: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="ck_auth_tokens_token_hash_sha256"):
        await insert_auth_token(db, token_hash=b"short")


async def test_auth_token_purpose_rejects_unknown(db: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="ck_auth_tokens_purpose_known"):
        await insert_auth_token(db, purpose="reset_password")


async def test_auth_token_expiry_must_follow_creation(db: AsyncConnection) -> None:
    with pytest.raises(IntegrityError, match="ck_auth_tokens_expires_after_created"):
        await insert_auth_token(db, expires_at=datetime.now(UTC) - timedelta(minutes=1))


async def test_auth_token_hash_is_unique(db: AsyncConnection) -> None:
    await insert_auth_token(db)

    with pytest.raises(IntegrityError, match="uq_auth_tokens_token_hash"):
        await insert_auth_token(db)


async def test_lichess_account_unique_per_provider_user(db: AsyncConnection) -> None:
    await insert_linked_account(db, await insert_user(db))

    with pytest.raises(IntegrityError, match="uq_linked_accounts_lichess_user"):
        await insert_linked_account(db, await insert_user(db))


async def test_two_users_link_one_chesscom_name(db: AsyncConnection) -> None:
    # No username proof, so two users may train on one public Chess.com player.
    await insert_linked_account(db, await insert_user(db), "chesscom", "hikaru")
    await insert_linked_account(db, await insert_user(db), "chesscom", "hikaru")

    result = await db.execute(text("SELECT count(*) FROM linked_accounts"))
    assert result.scalar_one() == 2


async def test_one_link_per_provider_per_user(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_linked_account(db, user_id, "chesscom", "hikaru")

    with pytest.raises(IntegrityError, match="uq_linked_accounts_user_id_provider"):
        await insert_linked_account(db, user_id, "chesscom", "magnus")


async def test_linked_account_provider_rejects_unknown(db: AsyncConnection) -> None:
    user_id = await insert_user(db)

    with pytest.raises(IntegrityError, match="ck_linked_accounts_provider_known"):
        await insert_linked_account(db, user_id, provider="fics")


async def test_deleting_user_deletes_linked_accounts(db: AsyncConnection) -> None:
    user_id = await insert_user(db)
    await insert_linked_account(db, user_id)

    await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user_id})

    result = await db.execute(text("SELECT count(*) FROM linked_accounts"))
    assert result.scalar_one() == 0
