"""The user's linked accounts: list them, and link a Chess.com username."""

from datetime import UTC, datetime
from uuid import UUID

import httpx
import pytest
from conftest import sign_in
from sqlalchemy import func, insert, select, text
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.auth.sessions import SESSION_COOKIE, create_session
from premove.db.models import Game, GameExport, LinkedAccount, User
from premove.importer.store import game_key

pytestmark = pytest.mark.anyio


async def sign_in_google(db: AsyncConnection, api: httpx.AsyncClient, sub: str = "g-1") -> UUID:
    """Create a Google-only user with a session, and give the client its cookie."""
    query = insert(User).values(google_sub=sub, age_confirmed_at=func.now()).returning(User.id)
    user_id: UUID = (await db.execute(query)).scalar_one()
    api.cookies.set(SESSION_COOKIE, await create_session(db, user_id))
    return user_id


async def link(api: httpx.AsyncClient, username: str) -> httpx.Response:
    return await api.put("/linked-accounts/chesscom", json={"username": username})


async def chesscom_account(db: AsyncConnection, user_id: UUID) -> tuple[UUID, str, str]:
    """Id, provider user id and username of the user's Chess.com link."""
    row = (
        await db.execute(
            select(LinkedAccount.id, LinkedAccount.provider_user_id, LinkedAccount.username).where(
                LinkedAccount.user_id == user_id, LinkedAccount.provider == "chesscom"
            )
        )
    ).one()
    return row.id, row.provider_user_id, row.username


async def add_game(db: AsyncConnection, account_id: UUID, game_id: str) -> None:
    """Store one Chess.com game and its line, as an import does."""
    key = game_key("chesscom", game_id, account_id)
    await db.execute(
        insert(Game).values(
            linked_account_id=account_id,
            provider_game_id=game_id,
            played_at=datetime(2026, 12, 1, tzinfo=UTC),
            speed="blitz",
            color="white",
            result="win",
            game_key=key,
        )
    )
    await db.execute(insert(GameExport).values(key=key, body="{}"))


async def count(db: AsyncConnection, table: str) -> int:
    value: int = (await db.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()
    return value


async def test_routes_need_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.get("/linked-accounts")).status_code == 401
    assert (await link(api, "hikaru")).status_code == 401


async def test_link_chesscom_for_google_user(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in_google(db, api)

    response = await link(api, "Hikaru_99")

    assert response.status_code == 200
    assert response.json() == {"provider": "chesscom", "username": "Hikaru_99"}
    _, provider_user_id, username = await chesscom_account(db, user_id)
    assert (provider_user_id, username) == ("hikaru_99", "Hikaru_99")
    listed = await api.get("/linked-accounts")
    assert listed.json() == [{"provider": "chesscom", "username": "Hikaru_99"}]


async def test_same_name_twice_is_no_change(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in_google(db, api)
    await link(api, "hikaru")
    account_id, _, _ = await chesscom_account(db, user_id)
    await add_game(db, account_id, "g1")

    response = await link(api, "hikaru")

    assert response.status_code == 200
    assert (await chesscom_account(db, user_id))[0] == account_id
    assert await count(db, "games") == 1


async def test_case_change_keeps_games(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in_google(db, api)
    await link(api, "hikaru")
    account_id, _, _ = await chesscom_account(db, user_id)
    await add_game(db, account_id, "g1")

    response = await link(api, "Hikaru")

    assert response.json() == {"provider": "chesscom", "username": "Hikaru"}
    assert await chesscom_account(db, user_id) == (account_id, "hikaru", "Hikaru")
    assert await count(db, "games") == 1
    assert await count(db, "game_exports") == 1


async def test_new_name_removes_old_games_and_exports(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in_google(db, api)
    await link(api, "hikaru")
    old_id, _, _ = await chesscom_account(db, user_id)
    await add_game(db, old_id, "g1")
    await add_game(db, old_id, "g2")

    response = await link(api, "magnus")

    assert response.json() == {"provider": "chesscom", "username": "magnus"}
    new_id, provider_user_id, _ = await chesscom_account(db, user_id)
    assert new_id != old_id
    assert provider_user_id == "magnus"
    assert await count(db, "games") == 0
    assert await count(db, "game_exports") == 0


async def test_new_name_keeps_other_users_games(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    other = await sign_in_google(db, api, "g-2")
    await link(api, "hikaru")
    other_account, _, _ = await chesscom_account(db, other)
    await add_game(db, other_account, "g1")
    await sign_in_google(db, api, "g-1")
    await link(api, "hikaru")

    await link(api, "magnus")

    assert await count(db, "games") == 1
    assert await count(db, "game_exports") == 1


@pytest.mark.parametrize("username", ["ab", "a" * 26, "a b", "a/b", "../x", ""])
async def test_bad_format_422(db: AsyncConnection, api: httpx.AsyncClient, username: str) -> None:
    await sign_in_google(db, api)

    assert (await link(api, username)).status_code == 422
    assert await count(db, "linked_accounts") == 0


async def test_lichess_user_gets_409(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api)

    response = await link(api, "hikaru")

    assert response.status_code == 409
    assert response.json()["detail"] == "Linking a second site comes later."
    assert await count(db, "linked_accounts") == 1


async def test_two_users_share_one_name(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in_google(db, api, "g-1")
    assert (await link(api, "hikaru")).status_code == 200
    await sign_in_google(db, api, "g-2")
    assert (await link(api, "Hikaru")).status_code == 200

    assert await count(db, "linked_accounts") == 2


async def test_get_lists_own_links_only(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api, "Magnus")
    await sign_in_google(db, api)
    assert (await api.get("/linked-accounts")).json() == []

    await sign_in(db, api, "Alireza")

    assert (await api.get("/linked-accounts")).json() == [
        {"provider": "lichess", "username": "Alireza"}
    ]
