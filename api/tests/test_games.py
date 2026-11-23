from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import pytest
from conftest import sign_in
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

pytestmark = pytest.mark.anyio

PLAYED_AT = datetime(2026, 11, 22, 10, 0, tzinfo=UTC)


def export_line(game_id: str) -> str:
    """A short real-shaped export line. The route returns it as stored."""
    return (
        f'{{"id":"{game_id}","variant":"standard","speed":"blitz","status":"mate",'
        '"moves":"e4 e5 Qh5 Nc6 Bc4 Nf6 Qxf7#","winner":"white"}'
    )


async def account_of(db: AsyncConnection, user_id: UUID) -> UUID:
    result = await db.execute(
        text("SELECT id FROM linked_accounts WHERE user_id = :user_id"), {"user_id": user_id}
    )
    account_id: UUID = result.scalar_one()
    return account_id


async def add_game(
    db: AsyncConnection,
    account_id: UUID,
    game_id: str,
    *,
    hours_ago: int = 0,
    analyzed: bool = False,
    with_export: bool = True,
) -> UUID:
    """Store one game and its export line. Return our game id."""
    key = f"lichess/{game_id}"
    if with_export:
        await db.execute(
            text("INSERT INTO game_exports (key, body) VALUES (:key, :body)"),
            {"key": key, "body": export_line(game_id)},
        )
    result = await db.execute(
        text(
            "INSERT INTO games (linked_account_id, provider_game_id, played_at, speed, color,"
            " result, game_key, analyzed_at, engine_sha256)"
            " VALUES (:account_id, :game_id, :played_at, 'blitz', 'white', 'win', :key,"
            " :analyzed_at, :engine)"
            " RETURNING id"
        ),
        {
            "account_id": account_id,
            "game_id": game_id,
            "played_at": PLAYED_AT - timedelta(hours=hours_ago),
            "key": key,
            "analyzed_at": PLAYED_AT if analyzed else None,
            "engine": "ab" if analyzed else None,
        },
    )
    our_id: UUID = result.scalar_one()
    return our_id


async def test_pending_needs_sign_in(api: httpx.AsyncClient) -> None:
    response = await api.get("/games/pending")

    assert response.status_code == 401


async def test_pending_lists_own_unanalyzed_games_newest_first(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    other = await account_of(db, await sign_in(db, api, "Hikaru"))
    await add_game(db, other, "hikaru01")
    account = await account_of(db, await sign_in(db, api, "Magnus"))
    older = await add_game(db, account, "older001", hours_ago=2)
    newer = await add_game(db, account, "newer001", hours_ago=1)
    await add_game(db, account, "done0001", analyzed=True)

    response = await api.get("/games/pending")

    assert response.status_code == 200
    assert response.json() == [
        {
            "id": str(newer),
            "color": "white",
            "played_at": "2026-11-22T09:00:00Z",
            "export": export_line("newer001"),
        },
        {
            "id": str(older),
            "color": "white",
            "played_at": "2026-11-22T08:00:00Z",
            "export": export_line("older001"),
        },
    ]


async def test_pending_respects_limit(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    account = await account_of(db, await sign_in(db, api))
    for hours in range(3):
        await add_game(db, account, f"game000{hours}", hours_ago=hours)

    response = await api.get("/games/pending", params={"limit": 2})

    assert [game["export"] for game in response.json()] == [
        export_line("game0000"),
        export_line("game0001"),
    ]


async def test_pending_defaults_to_ten_games(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    account = await account_of(db, await sign_in(db, api))
    for hours in range(11):
        await add_game(db, account, f"game{hours:04d}", hours_ago=hours)

    response = await api.get("/games/pending")

    assert len(response.json()) == 10


async def test_pending_is_empty_without_games(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api)

    response = await api.get("/games/pending")

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.parametrize("limit", [0, 21])
async def test_pending_rejects_limit_out_of_range(
    db: AsyncConnection, api: httpx.AsyncClient, limit: int
) -> None:
    await sign_in(db, api)

    response = await api.get("/games/pending", params={"limit": limit})

    assert response.status_code == 422


async def test_pending_skips_game_without_export(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    account = await account_of(db, await sign_in(db, api))
    await add_game(db, account, "lost0001", with_export=False)
    kept = await add_game(db, account, "kept0001", hours_ago=1)

    response = await api.get("/games/pending")

    assert response.status_code == 200
    assert [game["id"] for game in response.json()] == [str(kept)]
