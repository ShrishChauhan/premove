"""Account deletion and data export: the table map, `POST /me/delete`, `GET /me/export`."""

from datetime import date
from typing import Any
from uuid import UUID

import httpx
import pytest
from conftest import APP_URL, MemoryTodayCache, make_test_settings
from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncConnection
from user_seed import two_users

from premove.auth.sessions import SESSION_COOKIE
from premove.db.models import AuthToken, Base, GameExport, User
from premove.privacy.store import delete_user
from premove.privacy.tables import (
    EXPORT_LEAVES_OUT,
    SECRET_COLUMNS,
    SHARED_TABLES,
    USER_TABLES,
)
from premove.sessions.schemas import TodayEntry
from premove.settings import get_settings

pytestmark = pytest.mark.anyio

APP_ORIGIN = {"Origin": APP_URL}


async def counts(db: AsyncConnection, user_id: UUID) -> dict[str, int]:
    """Rows per user table that the owner filters find for the user."""
    result = {}
    for table, owned in USER_TABLES.items():
        query = select(func.count()).select_from(owned(user_id).subquery())
        result[table] = (await db.execute(query)).scalar_one()
    return result


async def export_keys(db: AsyncConnection) -> set[str]:
    return set((await db.execute(select(GameExport.key))).scalars())


async def user_exists(db: AsyncConnection, user_id: UUID) -> bool:
    return await db.scalar(select(func.count()).where(User.id == user_id)) == 1


def test_every_table_is_classified() -> None:
    assert set(USER_TABLES).isdisjoint(SHARED_TABLES)
    assert set(USER_TABLES) | SHARED_TABLES == set(Base.metadata.tables)


async def test_seed_covers_every_user_table(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    a, _ = await two_users(db, api)

    assert all(count >= 1 for count in (await counts(db, a)).values())


async def test_delete_removes_every_user_table(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    a, b = await two_users(db, api)
    before_b = await counts(db, b)

    await delete_user(db, a)

    assert set((await counts(db, a)).values()) == {0}
    assert await counts(db, b) == before_b


async def test_delete_reads_game_keys_before_user_delete(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    a, _ = await two_users(db, api)

    await delete_user(db, a)

    keys = await export_keys(db)
    assert "lichess/k1" not in keys
    assert {"lichess/k2", "lichess/b1"} <= keys
    # Each user's Chess.com line sits under their own account key.
    assert [key for key in keys if key.startswith("chesscom/")] == [
        key for key in keys if key.endswith("/c-bob")
    ]
    assert any(key.endswith("/c-bob") for key in keys)


async def test_delete_runs_in_one_transaction(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    a, _ = await two_users(db, api)
    before = await counts(db, a)
    savepoint = await db.begin_nested()

    await delete_user(db, a)
    await savepoint.rollback()

    assert await user_exists(db, a)
    assert await counts(db, a) == before
    assert "lichess/k1" in await export_keys(db)


async def test_delete_removes_auth_tokens_by_email(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    a, _ = await two_users(db, api)

    await delete_user(db, a)

    emails = set((await db.execute(select(AuthToken.email))).scalars())
    assert emails == {"bob@example.test"}


async def test_delete_drops_today_cache(
    db: AsyncConnection, api: httpx.AsyncClient, today_cache: MemoryTodayCache
) -> None:
    a, b = await two_users(db, api)
    entry = TodayEntry(
        day=date(2026, 12, 3), session_id=None, status="scheduled", items=[], timezone="UTC"
    )
    today_cache.entries[a] = entry
    today_cache.entries[b] = entry

    response = await api.post("/me/delete", headers=APP_ORIGIN)

    assert response.status_code == 303
    assert set(today_cache.entries) == {b}


async def test_delete_clears_cookie_and_redirects(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    a, _ = await two_users(db, api)

    response = await api.post("/me/delete", headers=APP_ORIGIN)

    assert response.status_code == 303
    assert response.headers["location"] == f"{APP_URL}/?deleted=1"
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f'{SESSION_COOKIE}="";')
    assert "Max-Age=0" in cookie
    assert not await user_exists(db, a)
    assert (await api.get("/me")).status_code == 401


async def test_delete_signed_out_is_401(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    response = await api.post("/me/delete", headers=APP_ORIGIN)

    assert response.status_code == 401


@pytest.mark.parametrize("headers", [{"Origin": "https://evil.example"}, {}])
async def test_delete_wrong_or_missing_origin_is_403(
    db: AsyncConnection, api: httpx.AsyncClient, headers: dict[str, str]
) -> None:
    a, _ = await two_users(db, api)

    response = await api.post("/me/delete", headers=headers)

    assert response.status_code == 403
    assert response.json() == {"detail": "Request origin not allowed."}
    assert await user_exists(db, a)


async def test_delete_accepts_app_url_with_trailing_slash(
    app: FastAPI, db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    # A config typo must not lock users out. The browser never sends the slash.
    settings = make_test_settings().model_copy(update={"app_url": APP_URL + "/"})
    app.dependency_overrides[get_settings] = lambda: settings
    a, _ = await two_users(db, api)

    response = await api.post("/me/delete", headers=APP_ORIGIN)

    assert response.status_code == 303
    assert response.headers["location"] == f"{APP_URL}/?deleted=1"
    assert not await user_exists(db, a)


async def export(api: httpx.AsyncClient) -> dict[str, list[dict[str, Any]]]:
    response = await api.get("/me/export")
    assert response.status_code == 200
    body: dict[str, list[dict[str, Any]]] = response.json()
    return body


async def test_export_has_every_user_table(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await two_users(db, api)

    body = await export(api)

    assert set(body) == set(USER_TABLES) - EXPORT_LEAVES_OUT
    assert {game["provider_game_id"] for game in body["games"]} == {"k1", "k2", "c-alice"}
    assert {account["provider"] for account in body["linked_accounts"]} == {"lichess", "chesscom"}


async def test_export_holds_no_secrets(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await two_users(db, api)

    body = await export(api)

    for table, columns in SECRET_COLUMNS.items():
        assert body[table], table
        for row in body[table]:
            assert columns.isdisjoint(row), table


async def test_export_holds_only_own_rows(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    a, b = await two_users(db, api)

    body = await export(api)

    assert [user["id"] for user in body["users"]] == [str(a)]
    assert str(b) not in str(body)
    assert "bob" not in str(body).lower()


async def test_export_sets_attachment_header(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await two_users(db, api)

    response = await api.get("/me/export")

    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment; filename=premove-export-")
    assert disposition.endswith(".json")


async def test_export_signed_out_is_401(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    response = await api.get("/me/export")

    assert response.status_code == 401
