import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import httpx
import pytest
from conftest import APP_URL, LICHESS_URL, make_test_settings
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.auth import oauth
from premove.auth.lichess import LichessAccount, get_lichess_client
from premove.auth.oauth import OAUTH_COOKIE, OAUTH_COOKIE_LOCAL, link_account
from premove.auth.pkce import challenge_s256
from premove.auth.sessions import SESSION_COOKIE
from premove.settings import get_settings

pytestmark = pytest.mark.anyio

LICHESS_TOKEN = "lio_fake_lichess_token"
CODE = "fake-auth-code"
CALLBACK = "/auth/lichess/callback"
FAILED = f"{APP_URL}/?signin=failed"
START = "/auth/lichess/start"
AGE_OK = {"age_confirmed": "true"}


@dataclass
class FakeLichess:
    """Answers like Lichess. Tests change the fields to make it fail."""

    token_status: int = 200
    token_network_error: bool = False
    revoke_status: int = 204
    account: dict[str, Any] = field(default_factory=lambda: {"id": "Magnus", "username": "Magnus"})
    token_forms: list[dict[str, list[str]]] = field(default_factory=list)
    account_reads: int = 0
    revoked: int = 0

    def handle(self, request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/api/token":
            if self.token_network_error:
                raise httpx.ConnectError("no route", request=request)
            self.token_forms.append(parse_qs(request.content.decode()))
            if self.token_status != 200:
                return httpx.Response(self.token_status, json={"error": "invalid_grant"})
            return httpx.Response(200, json={"token_type": "Bearer", "access_token": LICHESS_TOKEN})
        assert request.headers["authorization"] == f"Bearer {LICHESS_TOKEN}"
        if request.method == "GET" and request.url.path == "/api/account":
            self.account_reads += 1
            return httpx.Response(200, json=self.account)
        if request.method == "DELETE" and request.url.path == "/api/token":
            self.revoked += 1
            return httpx.Response(self.revoke_status)
        return httpx.Response(404)


@pytest.fixture
def lichess(app: FastAPI) -> FakeLichess:
    fake = FakeLichess()

    async def fake_client() -> AsyncIterator[httpx.AsyncClient]:
        transport = httpx.MockTransport(fake.handle)
        async with httpx.AsyncClient(transport=transport, base_url=LICHESS_URL) as client:
            yield client

    app.dependency_overrides[get_lichess_client] = fake_client
    return fake


async def start(api: httpx.AsyncClient) -> str:
    response = await api.get(START, params=AGE_OK)
    return parse_qs(urlsplit(response.headers["location"]).query)["state"][0]


async def count(db: AsyncConnection, table: str) -> int:
    return int((await db.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one())


async def all_rows_text(db: AsyncConnection) -> str:
    parts = []
    for table in ("users", "linked_accounts", "auth_sessions"):
        rows = await db.execute(text(f"SELECT row_to_json(t)::text FROM {table} t"))
        parts += [row[0] for row in rows]
    return "\n".join(parts)


async def test_start_redirects_to_lichess_with_pkce(api: httpx.AsyncClient) -> None:
    response = await api.get(START, params=AGE_OK)

    assert response.status_code == 302
    url = urlsplit(response.headers["location"])
    assert f"{url.scheme}://{url.netloc}{url.path}" == f"{LICHESS_URL}/oauth"
    query = {key: values[0] for key, values in parse_qs(url.query).items()}
    provider, state, verifier = api.cookies[OAUTH_COOKIE].split(".")
    assert provider == "lichess"
    assert query == {
        "response_type": "code",
        "client_id": "premove-test",
        "redirect_uri": f"{APP_URL}/api/auth/lichess/callback",
        "code_challenge_method": "S256",
        "code_challenge": challenge_s256(verifier),
        "state": state,
    }
    assert len(verifier) >= 43


@pytest.mark.parametrize("params", [{}, {"age_confirmed": "false"}])
async def test_start_without_age_confirmation_redirects_home(
    api: httpx.AsyncClient, params: dict[str, str]
) -> None:
    response = await api.get(START, params=params)

    assert response.status_code == 302
    assert response.headers["location"] == f"{APP_URL}/?signin=age"
    assert "set-cookie" not in response.headers


async def test_start_with_age_confirmation_redirects_to_lichess(api: httpx.AsyncClient) -> None:
    response = await api.get(START, params=AGE_OK)

    assert response.headers["location"].startswith(f"{LICHESS_URL}/oauth?")
    assert OAUTH_COOKIE in api.cookies


async def test_start_sets_oauth_cookie_flags(api: httpx.AsyncClient) -> None:
    cookie = (await api.get(START, params=AGE_OK)).headers["set-cookie"]

    # Browsers accept a __Host- cookie only with Secure, Path=/ and no Domain.
    assert cookie.startswith("__Host-premove_oauth=")
    assert "; Path=/;" in cookie or cookie.endswith("; Path=/")
    assert "domain" not in cookie.lower()
    assert "httponly" in cookie.lower()
    assert "samesite=lax" in cookie.lower()
    assert "max-age=600" in cookie.lower()
    assert "secure" in cookie.lower()


async def test_oauth_cookie_plain_name_when_not_secure(
    app: FastAPI, api: httpx.AsyncClient
) -> None:
    app.dependency_overrides[get_settings] = lambda: make_test_settings().model_copy(
        update={"cookie_secure": False}
    )

    cookie = (await api.get(START, params=AGE_OK)).headers["set-cookie"]

    assert cookie.startswith(f"{OAUTH_COOKIE_LOCAL}=")
    assert "secure" not in cookie.lower()


async def test_callback_signs_in_new_user(
    db: AsyncConnection, api: httpx.AsyncClient, lichess: FakeLichess
) -> None:
    state = await start(api)
    verifier = api.cookies[OAUTH_COOKIE].split(".")[2]

    response = await api.get(CALLBACK, params={"code": CODE, "state": state})

    assert response.status_code == 302
    assert response.headers["location"] == APP_URL
    form = lichess.token_forms[0]
    assert form == {
        "grant_type": ["authorization_code"],
        "code": [CODE],
        "code_verifier": [verifier],
        "redirect_uri": [f"{APP_URL}/api/auth/lichess/callback"],
        "client_id": ["premove-test"],
    }
    assert lichess.account_reads == 1
    assert lichess.revoked == 1
    linked = (
        await db.execute(text("SELECT provider_user_id, username FROM linked_accounts"))
    ).one()
    assert tuple(linked) == ("magnus", "Magnus")
    assert SESSION_COOKIE in api.cookies
    assert (await api.get("/me")).json()["username"] == "Magnus"


async def test_callback_clears_oauth_cookie_on_success(
    api: httpx.AsyncClient, lichess: FakeLichess
) -> None:
    state = await start(api)

    response = await api.get(CALLBACK, params={"code": CODE, "state": state})

    assert f'{OAUTH_COOKIE}=""' in response.headers["set-cookie"]
    assert OAUTH_COOKIE not in api.cookies


async def test_second_sign_in_reuses_user_and_updates_username(
    db: AsyncConnection, api: httpx.AsyncClient, lichess: FakeLichess
) -> None:
    await api.get(CALLBACK, params={"code": CODE, "state": await start(api)})
    lichess.account = {"id": "magnus", "username": "MAGNUS"}

    await api.get(CALLBACK, params={"code": CODE, "state": await start(api)})

    assert await count(db, "users") == 1
    username = (await db.execute(text("SELECT username FROM linked_accounts"))).scalar_one()
    assert username == "MAGNUS"


async def test_callback_sets_age_confirmed_at(
    db: AsyncConnection, api: httpx.AsyncClient, lichess: FakeLichess
) -> None:
    await api.get(CALLBACK, params={"code": CODE, "state": await start(api)})

    confirmed = (await db.execute(text("SELECT age_confirmed_at FROM users"))).scalar_one()

    assert confirmed is not None
    assert abs(datetime.now(UTC) - confirmed) < timedelta(minutes=1)


async def test_second_sign_in_keeps_first_age_confirmed_at(
    db: AsyncConnection, api: httpx.AsyncClient, lichess: FakeLichess
) -> None:
    await api.get(CALLBACK, params={"code": CODE, "state": await start(api)})
    first = datetime(2026, 1, 1, tzinfo=UTC)
    await db.execute(text("UPDATE users SET age_confirmed_at = :first"), {"first": first})

    await api.get(CALLBACK, params={"code": CODE, "state": await start(api)})

    confirmed = (await db.execute(text("SELECT age_confirmed_at FROM users"))).scalar_one()
    assert confirmed == first


async def test_lichess_token_is_never_stored(
    db: AsyncConnection, api: httpx.AsyncClient, lichess: FakeLichess
) -> None:
    await api.get(CALLBACK, params={"code": CODE, "state": await start(api)})

    stored = await all_rows_text(db)

    assert stored
    assert LICHESS_TOKEN not in stored
    assert CODE not in stored


async def test_failed_revoke_still_signs_in(api: httpx.AsyncClient, lichess: FakeLichess) -> None:
    lichess.revoke_status = 500

    response = await api.get(CALLBACK, params={"code": CODE, "state": await start(api)})

    assert response.headers["location"] == APP_URL
    assert SESSION_COOKIE in api.cookies


async def test_no_log_holds_code_verifier_or_token(
    api: httpx.AsyncClient, lichess: FakeLichess, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    state = await start(api)
    verifier = api.cookies[OAUTH_COOKIE].split(".")[2]
    lichess.revoke_status = 500

    await api.get(CALLBACK, params={"code": CODE, "state": state})

    # Leave out the test client's own request lines. They log the URL it sent.
    logged = "\n".join(
        record.getMessage()
        for record in caplog.records
        if not record.getMessage().startswith("HTTP Request: GET https://test/")
    )
    for secret in (CODE, verifier, LICHESS_TOKEN):
        assert secret not in logged


@pytest.mark.parametrize(
    "params",
    [
        {"code": CODE, "state": "wrong-state"},
        {"code": CODE},
        {"error": "access_denied", "error_description": "user cancelled"},
    ],
)
async def test_bad_callback_fails_without_rows(
    db: AsyncConnection, api: httpx.AsyncClient, lichess: FakeLichess, params: dict[str, str]
) -> None:
    await start(api)

    response = await api.get(CALLBACK, params=params)

    assert response.headers["location"] == FAILED
    assert f'{OAUTH_COOKIE}=""' in response.headers["set-cookie"]
    assert lichess.token_forms == []
    assert await count(db, "users") == 0


async def test_callback_without_oauth_cookie_fails(
    db: AsyncConnection, api: httpx.AsyncClient, lichess: FakeLichess
) -> None:
    state = await start(api)
    api.cookies.delete(OAUTH_COOKIE)

    response = await api.get(CALLBACK, params={"code": CODE, "state": state})

    assert response.headers["location"] == FAILED
    assert await count(db, "users") == 0


@pytest.mark.parametrize("status", [400, 500])
async def test_lichess_token_error_fails_without_rows(
    db: AsyncConnection, api: httpx.AsyncClient, lichess: FakeLichess, status: int
) -> None:
    lichess.token_status = status

    response = await api.get(CALLBACK, params={"code": CODE, "state": await start(api)})

    assert response.headers["location"] == FAILED
    assert f'{OAUTH_COOKIE}=""' in response.headers["set-cookie"]
    assert await count(db, "users") == 0


async def test_lichess_network_error_fails_without_rows(
    db: AsyncConnection, api: httpx.AsyncClient, lichess: FakeLichess
) -> None:
    lichess.token_network_error = True

    response = await api.get(CALLBACK, params={"code": CODE, "state": await start(api)})

    assert response.headers["location"] == FAILED
    assert await count(db, "users") == 0


async def test_disabled_account_fails_without_rows(
    db: AsyncConnection, api: httpx.AsyncClient, lichess: FakeLichess
) -> None:
    lichess.account = {"id": "closed", "username": "Closed", "disabled": True}

    response = await api.get(CALLBACK, params={"code": CODE, "state": await start(api)})

    assert response.headers["location"] == FAILED
    assert lichess.revoked == 1
    assert await count(db, "users") == 0


async def test_callback_refuses_google_cookie(
    db: AsyncConnection, api: httpx.AsyncClient, lichess: FakeLichess
) -> None:
    # Both flows share the cookie. A Google start must not finish at the Lichess callback.
    response = await api.get("/auth/google/start", params=AGE_OK)
    state = parse_qs(urlsplit(response.headers["location"]).query)["state"][0]

    response = await api.get(CALLBACK, params={"code": CODE, "state": state})

    assert response.headers["location"] == FAILED
    assert lichess.token_forms == []
    assert await count(db, "users") == 0


async def test_state_works_once(api: httpx.AsyncClient, lichess: FakeLichess) -> None:
    state = await start(api)
    await api.get(CALLBACK, params={"code": CODE, "state": state})

    response = await api.get(CALLBACK, params={"code": CODE, "state": state})

    assert response.headers["location"] == FAILED


async def test_link_account_twice_gives_one_user(db: AsyncConnection) -> None:
    account = LichessAccount(id="NewPlayer", username="NewPlayer", disabled=False)

    first = await link_account(db, account)
    second = await link_account(db, account)

    assert first == second
    assert await count(db, "users") == 1
    assert await count(db, "linked_accounts") == 1


async def test_link_account_works_past_the_fifth_run(db: AsyncConnection) -> None:
    # Postgres may plan a prepared statement without its values from the sixth run on.
    for n in range(8):
        await link_account(db, LichessAccount(id=f"new{n}", username=f"New{n}", disabled=False))

    assert await count(db, "linked_accounts") == 8


async def test_link_account_race_keeps_winner(
    db: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    account = LichessAccount(id="racer", username="Racer", disabled=False)
    winner = await link_account(db, account)

    real_lookup = oauth.find_linked_user
    lookups = 0

    # The loser's first lookup ran before the winner's insert, so it saw no row.
    async def first_lookup_misses(db: AsyncConnection, provider_user_id: str) -> UUID | None:
        nonlocal lookups
        lookups += 1
        return None if lookups == 1 else await real_lookup(db, provider_user_id)

    monkeypatch.setattr(oauth, "find_linked_user", first_lookup_misses)

    loser = await link_account(db, account)

    assert loser == winner
    assert lookups == 2
    assert await count(db, "users") == 1
    assert await count(db, "linked_accounts") == 1
