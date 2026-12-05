import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import httpx
import pytest
from conftest import APP_URL, make_test_settings
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.auth import google_oauth
from premove.auth.google import (
    GoogleAccount,
    get_google_client,
)
from premove.auth.google_oauth import link_google
from premove.auth.oauth import OAUTH_COOKIE
from premove.auth.pkce import challenge_s256
from premove.auth.sessions import SESSION_COOKIE
from premove.settings import (
    GOOGLE_AUTH_URL,
    GOOGLE_TOKEN_URL,
    GOOGLE_USERINFO_URL,
    PLACEHOLDER,
    get_settings,
)

pytestmark = pytest.mark.anyio

GOOGLE_TOKEN = "ya29.fake_google_token"
CODE = "fake-google-code"
CALLBACK = "/auth/google/callback"
FAILED = f"{APP_URL}/?signin=failed"
START = "/auth/google/start"
AGE_OK = {"age_confirmed": "true"}
SUB = "109876543210987654321"
EMAIL = "Player@Example.com"


@dataclass
class FakeGoogle:
    """Answers like Google. Tests change the fields to make it fail."""

    token_status: int = 200
    token_network_error: bool = False
    userinfo: dict[str, Any] = field(
        default_factory=lambda: {"sub": SUB, "email": EMAIL, "email_verified": True}
    )
    token_forms: list[dict[str, list[str]]] = field(default_factory=list)
    userinfo_reads: int = 0

    def handle(self, request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and str(request.url) == GOOGLE_TOKEN_URL:
            if self.token_network_error:
                raise httpx.ConnectError("no route", request=request)
            self.token_forms.append(parse_qs(request.content.decode()))
            if self.token_status != 200:
                return httpx.Response(self.token_status, json={"error": "invalid_grant"})
            return httpx.Response(200, json={"token_type": "Bearer", "access_token": GOOGLE_TOKEN})
        if request.method == "GET" and str(request.url) == GOOGLE_USERINFO_URL:
            assert request.headers["authorization"] == f"Bearer {GOOGLE_TOKEN}"
            self.userinfo_reads += 1
            return httpx.Response(200, json=self.userinfo)
        return httpx.Response(404)


@pytest.fixture
def google(app: FastAPI) -> FakeGoogle:
    fake = FakeGoogle()

    async def fake_client() -> AsyncIterator[httpx.AsyncClient]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake.handle)) as client:
            yield client

    app.dependency_overrides[get_google_client] = fake_client
    return fake


async def start(api: httpx.AsyncClient, path: str = START) -> str:
    response = await api.get(path, params=AGE_OK)
    return parse_qs(urlsplit(response.headers["location"]).query)["state"][0]


async def sign_in(api: httpx.AsyncClient) -> httpx.Response:
    return await api.get(CALLBACK, params={"code": CODE, "state": await start(api)})


async def count(db: AsyncConnection, table: str) -> int:
    return int((await db.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one())


async def all_rows_text(db: AsyncConnection) -> str:
    parts = []
    for table in ("users", "linked_accounts", "auth_sessions"):
        rows = await db.execute(text(f"SELECT row_to_json(t)::text FROM {table} t"))
        parts += [row[0] for row in rows]
    return "\n".join(parts)


async def assert_failed_without_rows(db: AsyncConnection, response: httpx.Response) -> None:
    assert response.headers["location"] == FAILED
    assert f'{OAUTH_COOKIE}=""' in response.headers["set-cookie"]
    assert SESSION_COOKIE not in response.cookies
    assert await count(db, "users") == 0


@pytest.mark.parametrize("params", [{}, {"age_confirmed": "false"}])
async def test_start_without_age_confirmation_redirects_home(
    api: httpx.AsyncClient, params: dict[str, str]
) -> None:
    response = await api.get(START, params=params)

    assert response.status_code == 302
    assert response.headers["location"] == f"{APP_URL}/?signin=age"
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("setting", ["google_client_id", "google_client_secret"])
async def test_start_while_unconfigured_redirects_unavailable(
    app: FastAPI, api: httpx.AsyncClient, setting: str
) -> None:
    app.dependency_overrides[get_settings] = lambda: make_test_settings().model_copy(
        update={setting: PLACEHOLDER}
    )

    response = await api.get(START, params=AGE_OK)

    assert response.status_code == 302
    assert response.headers["location"] == f"{APP_URL}/?signin=unavailable"
    assert "set-cookie" not in response.headers


async def test_start_redirects_to_google_with_pkce(api: httpx.AsyncClient) -> None:
    response = await api.get(START, params=AGE_OK)

    assert response.status_code == 302
    url = urlsplit(response.headers["location"])
    assert f"{url.scheme}://{url.netloc}{url.path}" == GOOGLE_AUTH_URL
    query = {key: values[0] for key, values in parse_qs(url.query).items()}
    provider, state, verifier = api.cookies[OAUTH_COOKIE].split(".")
    assert provider == "google"
    assert query == {
        "response_type": "code",
        "client_id": "google-test-client",
        "redirect_uri": f"{APP_URL}/api/auth/google/callback",
        "scope": "openid email",
        "code_challenge_method": "S256",
        "code_challenge": challenge_s256(verifier),
        "state": state,
    }
    assert len(verifier) >= 43
    cookie = response.headers["set-cookie"].lower()
    for flag in ("httponly", "samesite=lax", "max-age=600", "secure", "path=/"):
        assert flag in cookie


async def test_callback_signs_in_new_user(
    db: AsyncConnection, api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    response = await sign_in(api)

    assert response.status_code == 302
    assert response.headers["location"] == APP_URL
    assert google.userinfo_reads == 1
    row = (await db.execute(text("SELECT google_sub, email, age_confirmed_at FROM users"))).one()
    assert row.google_sub == SUB
    assert row.email == EMAIL.lower()
    assert abs(datetime.now(UTC) - row.age_confirmed_at) < timedelta(minutes=1)
    assert await count(db, "linked_accounts") == 0
    assert SESSION_COOKIE in api.cookies
    assert f'{OAUTH_COOKIE}=""' in response.headers["set-cookie"]


async def test_token_request_sends_secret_and_verifier(
    api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    state = await start(api)
    verifier = api.cookies[OAUTH_COOKIE].split(".")[2]

    await api.get(CALLBACK, params={"code": CODE, "state": state})

    assert google.token_forms == [
        {
            "grant_type": ["authorization_code"],
            "code": [CODE],
            "code_verifier": [verifier],
            "redirect_uri": [f"{APP_URL}/api/auth/google/callback"],
            "client_id": ["google-test-client"],
            "client_secret": ["google-test-secret"],
        }
    ]


async def test_second_sign_in_reuses_user_and_updates_email(
    db: AsyncConnection, api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    await sign_in(api)
    google.userinfo = {"sub": SUB, "email": "New@Example.com", "email_verified": True}

    await sign_in(api)

    assert await count(db, "users") == 1
    email = (await db.execute(text("SELECT email FROM users"))).scalar_one()
    assert email == "new@example.com"


async def test_second_sign_in_keeps_first_age_confirmed_at(
    db: AsyncConnection, api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    await sign_in(api)
    first = datetime(2026, 1, 1, tzinfo=UTC)
    await db.execute(text("UPDATE users SET age_confirmed_at = :first"), {"first": first})

    await sign_in(api)

    confirmed = (await db.execute(text("SELECT age_confirmed_at FROM users"))).scalar_one()
    assert confirmed == first


async def test_email_held_by_another_user_stays_null(
    db: AsyncConnection, api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    await db.execute(text("INSERT INTO users (email) VALUES (:email)"), {"email": EMAIL.lower()})

    response = await sign_in(api)

    assert response.headers["location"] == APP_URL
    email = (
        await db.execute(text("SELECT email FROM users WHERE google_sub = :sub"), {"sub": SUB})
    ).scalar_one()
    assert email is None


@pytest.mark.parametrize(
    "userinfo",
    [
        {"sub": SUB, "email": EMAIL, "email_verified": False},
        {"sub": SUB, "email": EMAIL},
        {"sub": SUB, "email_verified": True},
        {"email": EMAIL, "email_verified": True},
        {"sub": "", "email": EMAIL, "email_verified": True},
    ],
    ids=["unverified", "no-verified-flag", "no-email", "no-sub", "empty-sub"],
)
async def test_bad_userinfo_fails_without_rows(
    db: AsyncConnection, api: httpx.AsyncClient, google: FakeGoogle, userinfo: dict[str, Any]
) -> None:
    google.userinfo = userinfo

    await assert_failed_without_rows(db, await sign_in(api))


@pytest.mark.parametrize("status", [400, 500])
async def test_token_error_fails_without_rows(
    db: AsyncConnection, api: httpx.AsyncClient, google: FakeGoogle, status: int
) -> None:
    google.token_status = status

    await assert_failed_without_rows(db, await sign_in(api))
    assert google.userinfo_reads == 0


async def test_network_error_fails_without_rows(
    db: AsyncConnection, api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    google.token_network_error = True

    await assert_failed_without_rows(db, await sign_in(api))


@pytest.mark.parametrize(
    "params",
    [
        {"code": CODE, "state": "wrong-state"},
        {"code": CODE},
        {"error": "access_denied"},
    ],
)
async def test_bad_state_fails_without_rows(
    db: AsyncConnection, api: httpx.AsyncClient, google: FakeGoogle, params: dict[str, str]
) -> None:
    await start(api)

    await assert_failed_without_rows(db, await api.get(CALLBACK, params=params))
    assert google.token_forms == []


async def test_callback_without_oauth_cookie_fails(
    db: AsyncConnection, api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    state = await start(api)
    api.cookies.delete(OAUTH_COOKIE)

    response = await api.get(CALLBACK, params={"code": CODE, "state": state})

    assert response.headers["location"] == FAILED
    assert google.token_forms == []
    assert await count(db, "users") == 0


async def test_callback_refuses_lichess_cookie(
    db: AsyncConnection, api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    # Both flows share the cookie. A Lichess start must not finish at the Google callback.
    state = await start(api, "/auth/lichess/start")

    response = await api.get(CALLBACK, params={"code": CODE, "state": state})

    await assert_failed_without_rows(db, response)
    assert google.token_forms == []


async def test_state_works_once(api: httpx.AsyncClient, google: FakeGoogle) -> None:
    state = await start(api)
    await api.get(CALLBACK, params={"code": CODE, "state": state})

    response = await api.get(CALLBACK, params={"code": CODE, "state": state})

    assert response.headers["location"] == FAILED


async def test_google_token_is_never_stored(
    db: AsyncConnection, api: httpx.AsyncClient, google: FakeGoogle
) -> None:
    await sign_in(api)

    stored = await all_rows_text(db)

    assert SUB in stored
    assert GOOGLE_TOKEN not in stored
    assert CODE not in stored


async def test_no_log_holds_code_verifier_token_or_email(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    google: FakeGoogle,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    state = await start(api)
    verifier = api.cookies[OAUTH_COOKIE].split(".")[2]
    await api.get(CALLBACK, params={"code": CODE, "state": state})
    # A failing sign-in logs too. It must not hold the email either.
    google.userinfo = {"sub": SUB, "email": EMAIL, "email_verified": False}
    await sign_in(api)

    # Leave out the test client's own request lines. They log the URL it sent.
    logged = "\n".join(
        record.getMessage()
        for record in caplog.records
        if not record.getMessage().startswith("HTTP Request: GET https://test/")
    )
    assert "sign-in failed" in logged
    for secret in (CODE, verifier, GOOGLE_TOKEN, EMAIL, EMAIL.lower()):
        assert secret not in logged


async def test_me_after_google_sign_in(api: httpx.AsyncClient, google: FakeGoogle) -> None:
    await sign_in(api)

    response = await api.get("/me")

    assert response.status_code == 200
    # Google gives no name. The web app shows the email instead.
    assert response.json()["username"] is None
    assert response.json()["email"] == EMAIL.lower()


async def test_link_google_twice_gives_one_user(db: AsyncConnection) -> None:
    account = GoogleAccount(sub=SUB, email=EMAIL, email_verified=True)

    first = await link_google(db, account)
    second = await link_google(db, account)

    assert first == second
    assert await count(db, "users") == 1


async def test_link_google_race_keeps_winner(
    db: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    account = GoogleAccount(sub=SUB, email=EMAIL, email_verified=True)
    winner = await link_google(db, account)

    real_lookup = google_oauth.find_google_user
    lookups = 0

    # The loser's first lookup ran before the winner's insert, so it saw no row.
    async def first_lookup_misses(db: AsyncConnection, sub: str) -> UUID | None:
        nonlocal lookups
        lookups += 1
        return None if lookups == 1 else await real_lookup(db, sub)

    monkeypatch.setattr(google_oauth, "find_google_user", first_lookup_misses)

    loser = await link_google(db, account)

    assert loser == winner
    assert lookups == 2
    assert await count(db, "users") == 1
