from datetime import UTC, datetime, timedelta

import httpx
import pytest
from conftest import APP_URL, make_test_settings, sign_in
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.auth.sessions import (
    SESSION_COOKIE,
    SESSION_COOKIE_LOCAL,
    create_session,
    hash_token,
)
from premove.settings import get_settings

pytestmark = pytest.mark.anyio


async def expires_at(db: AsyncConnection) -> datetime:
    result = await db.execute(text("SELECT expires_at FROM auth_sessions"))
    value: datetime = result.scalar_one()
    return value


async def age_session(db: AsyncConnection, days: int) -> None:
    # Move the session back in time, as if it was made `days` ago.
    await db.execute(
        text(
            "UPDATE auth_sessions SET created_at = now() - make_interval(days => :days),"
            " expires_at = now() + make_interval(days => 30 - :days)"
        ),
        {"days": days},
    )


async def test_create_session_stores_hash_not_token(db: AsyncConnection) -> None:
    result = await db.execute(text("INSERT INTO users DEFAULT VALUES RETURNING id"))
    token = await create_session(db, result.scalar_one())

    stored = (await db.execute(text("SELECT token_hash FROM auth_sessions"))).scalar_one()

    assert stored == hash_token(token)
    assert token.encode() not in stored


async def test_me_returns_signed_in_user(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api, "Magnus")

    response = await api.get("/me")

    assert response.status_code == 200
    assert response.json() == {"user_id": str(user_id), "username": "Magnus", "email": None}


async def test_me_returns_email(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api, "Magnus")
    await db.execute(
        text("UPDATE users SET email = 'magnus@example.com' WHERE id = :id"), {"id": user_id}
    )

    response = await api.get("/me")

    assert response.json()["email"] == "magnus@example.com"


async def test_me_401_without_cookie(api: httpx.AsyncClient) -> None:
    response = await api.get("/me")

    assert response.status_code == 401


async def test_me_401_with_unknown_token(api: httpx.AsyncClient) -> None:
    api.cookies.set(SESSION_COOKIE, "not-a-session")

    response = await api.get("/me")

    assert response.status_code == 401


async def test_me_401_when_session_expired(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api)
    await db.execute(
        text(
            "UPDATE auth_sessions SET created_at = now() - interval '31 days',"
            " expires_at = now() - interval '1 second'"
        )
    )

    response = await api.get("/me")

    assert response.status_code == 401


async def test_fresh_session_is_not_renewed(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api)
    before = await expires_at(db)

    response = await api.get("/me")

    assert await expires_at(db) == before
    assert "set-cookie" not in response.headers


async def test_day_old_session_is_renewed(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api)
    await age_session(db, days=2)

    response = await api.get("/me")

    assert await expires_at(db) > datetime.now(UTC) + timedelta(days=29, hours=23)
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{SESSION_COOKIE}=")
    assert "Max-Age=2592000" in cookie


async def test_sign_out_deletes_session_and_clears_cookie(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)

    response = await api.post("/auth/sign-out")

    assert response.status_code == 303
    assert response.headers["location"] == APP_URL
    assert f'{SESSION_COOKIE}=""' in response.headers["set-cookie"]
    count = (await db.execute(text("SELECT count(*) FROM auth_sessions"))).scalar_one()
    assert count == 0
    assert (await api.get("/me")).status_code == 401


async def test_session_cookie_flags(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api)
    await age_session(db, days=2)

    cookie = (await api.get("/me")).headers["set-cookie"]

    # Browsers accept a __Host- cookie only with Secure, Path=/ and no Domain.
    assert cookie.startswith("__Host-premove_session=")
    assert "; Path=/;" in cookie or cookie.endswith("; Path=/")
    assert "domain" not in cookie.lower()
    assert "httponly" in cookie.lower()
    assert "samesite=lax" in cookie.lower()
    assert "secure" in cookie.lower()


async def test_session_cookie_not_secure_when_setting_off(
    app: FastAPI, db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    app.dependency_overrides[get_settings] = lambda: make_test_settings().model_copy(
        update={"cookie_secure": False}
    )
    await sign_in(db, api)
    # Local http mode reads and writes the plain name.
    api.cookies.set(SESSION_COOKIE_LOCAL, api.cookies[SESSION_COOKIE])
    api.cookies.delete(SESSION_COOKIE)
    await age_session(db, days=2)

    cookie = (await api.get("/me")).headers["set-cookie"]

    assert cookie.startswith(f"{SESSION_COOKIE_LOCAL}=")
    assert "secure" not in cookie.lower()
