"""Chess.com import routes, the pending list and the analysis replay for Chess.com games."""

import json
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_chesscom_mapping import line
from test_games import stored_rows, upload_body, uploaded_move
from test_games_import import NOW, Clock, clock, count, last_synced
from test_guest_upload import UUID_ID, attempt
from test_linked_accounts import sign_in_google

from premove.db.models import Game, GameExport, LinkedAccount
from premove.games.imports import IMPORT_COOLDOWN
from premove.importer.chesscom import STORED_KEYS
from premove.importer.sync import FIRST_SYNC_MAX_GAMES, NEXT_SYNC_MAX_GAMES, SINCE_OVERLAP

pytestmark = pytest.mark.anyio

__all__ = ["clock"]

# 3+2 blitz with tenths. The same moves as `test_games.export_line`, so `upload_body` fits.
MATE_PGN = (
    '[Event "Live Chess"]\n[White "Fixture_Alpha"]\n[Black "fixture-bravo"]\n\n'
    "1. e4 {[%clk 0:02:59]} 1... e5 {[%clk 0:03:01]} 2. Qh5 {[%clk 0:02:57]} "
    "2... Nc6 {[%clk 0:02:58.5]} 3. Bc4 {[%clk 0:02:54]} 3... Nf6 {[%clk 0:02:57]} "
    "4. Qxf7# {[%clk 0:02:51]} 1-0"
)


def mate_game(uuid: str = "u-mate-1") -> str:
    return line(uuid=uuid, pgn=MATE_PGN)


async def link(api: httpx.AsyncClient, username: str = "Fixture_Alpha") -> None:
    response = await api.put("/linked-accounts/chesscom", json={"username": username})
    assert response.status_code == 200


async def upload(api: httpx.AsyncClient, lines: list[str]) -> httpx.Response:
    return await api.post("/games/import/chesscom", json={"lines": lines})


async def linked_user(db: AsyncConnection, api: httpx.AsyncClient, sub: str = "g-1") -> UUID:
    user_id = await sign_in_google(db, api, sub)
    await link(api)
    return user_id


async def test_routes_need_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.get("/games/import/chesscom")).status_code == 401
    assert (await upload(api, [])).status_code == 401


async def test_404_without_a_chesscom_link(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in_google(db, api)

    plan = await api.get("/games/import/chesscom")

    assert plan.status_code == 404
    assert plan.json()["detail"] == "No linked Chess.com account"
    assert (await upload(api, [])).status_code == 404


async def test_plan_asks_for_100_first_then_200_since_the_last_import(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    await linked_user(db, api)

    first = await api.get("/games/import/chesscom")

    assert first.json() == {
        "username": "Fixture_Alpha",
        "since_ms": None,
        "max": FIRST_SYNC_MAX_GAMES,
    }
    await upload(api, [])
    clock.now = NOW + IMPORT_COOLDOWN
    later = await api.get("/games/import/chesscom")
    since = int((NOW - SINCE_OVERLAP).timestamp() * 1000)
    assert later.json() == {
        "username": "Fixture_Alpha",
        "since_ms": since,
        "max": NEXT_SYNC_MAX_GAMES,
    }


async def test_upload_stores_games_and_moves_last_synced(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    user_id = await linked_user(db, api)

    response = await upload(api, [mate_game("u1"), mate_game("u2"), "not json"])

    assert response.status_code == 201
    assert response.json() == {"new_games": 2, "skipped": 1}
    assert await count(db, "games") == 2
    assert await last_synced(db, user_id) == NOW


async def test_second_upload_in_the_cooldown_is_429(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    await linked_user(db, api)
    await upload(api, [])

    plan = await api.get("/games/import/chesscom")
    again = await upload(api, [mate_game()])

    assert plan.status_code == 429
    assert again.status_code == 429
    assert await count(db, "games") == 0


async def test_stored_line_holds_only_whitelisted_keys_under_the_account_key(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    user_id = await linked_user(db, api)

    await upload(api, [mate_game("u1")])

    account_id = (
        await db.execute(select(LinkedAccount.id).where(LinkedAccount.user_id == user_id))
    ).scalar_one()
    key = (await db.execute(select(Game.game_key))).scalar_one()
    assert key == f"chesscom/{account_id}/u1"
    body = (await db.execute(select(GameExport.body).where(GameExport.key == key))).scalar_one()
    assert set(json.loads(body)) == STORED_KEYS
    assert "accurac" not in body


async def test_a_shared_name_imports_into_each_users_own_account(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    await linked_user(db, api, "g-1")
    await upload(api, [mate_game("u1")])
    await linked_user(db, api, "g-2")

    response = await upload(api, [mate_game("u1")])

    assert response.json() == {"new_games": 1, "skipped": 0}
    keys = (await db.execute(text("SELECT count(DISTINCT game_key) FROM games"))).scalar_one()
    assert keys == 2


async def test_lichess_routes_ignore_the_chesscom_link(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    await linked_user(db, api)

    assert (await api.get("/games/import")).status_code == 404


async def own_chesscom_game(db: AsyncConnection, api: httpx.AsyncClient) -> str:
    await linked_user(db, api)
    await upload(api, [mate_game()])
    pending = (await api.get("/games/pending")).json()
    assert len(pending) == 1
    game: dict[str, Any] = pending[0]
    assert game["provider"] == "chesscom"
    assert json.loads(game["export"])["uuid"] == "u-mate-1"
    return str(game["id"])


async def test_analysis_replays_chesscom_pgn(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    game = await own_chesscom_game(db, api)

    response = await api.post(f"/games/{game}/analysis", json=upload_body())

    assert response.status_code == 201
    rows = await stored_rows(db, UUID(game))
    assert [row["move_uci"] for row in rows] == ["e2e4", "d1h5", "f1c4", "h5f7"]
    # Chess.com adds the increment on the first move too: 180 + 2 - 179 s is 3 s.
    assert [(row["clock_ms"], row["think_ms"]) for row in rows] == [
        (179000, 3000),
        (177000, 4000),
        (174000, 5000),
        (171000, 5000),
    ]


async def test_analysis_refuses_a_black_ply_for_white(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    game = await own_chesscom_game(db, api)

    response = await api.post(f"/games/{game}/analysis", json=upload_body([uploaded_move(1)]))

    assert response.status_code == 422


async def test_chesscom_import_converts_a_waiting_guest_upload(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await linked_user(db, api)
    body = {
        "client_id": str(uuid4()),
        "report": {"provider": "chesscom", "username": "fixture_alpha"},
        "attempts": [attempt(game_id=UUID_ID)],
    }
    assert (await api.post("/guest-upload", json=body)).status_code == 201
    assert await count(db, "sessions") == 0

    assert (await upload(api, [mate_game(UUID_ID)])).status_code == 201

    assert await count(db, "sessions") == 1
    assert await count(db, "attempts") == 1
