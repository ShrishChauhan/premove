"""Card sessions (design row D10): `POST /sessions/card` and the extra-session rules."""

from datetime import timedelta
from uuid import UUID

import httpx
import pytest
from conftest import sign_in
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_games import account_of
from test_session_card import loose_knight, loose_puzzle
from test_session_progress import attempt
from test_session_store import insert_game, insert_move, insert_puzzles
from test_sessions_today import NOW, ready_user

from premove.sessions.router import utc_now

pytestmark = pytest.mark.anyio

HANGING = {"concept_key": "hanging-piece"}


@pytest.fixture
def at_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


async def loose_moves(db: AsyncConnection, user_id: UUID, count: int) -> None:
    """One analyzed game where the user missed `count` loose knights."""
    game_id = await insert_game(db, await account_of(db, user_id), NOW - timedelta(hours=1))
    for index in range(count):
        await insert_move(
            db, game_id, 5 + 2 * index, epd=loose_knight(index), move="e1f1", best="d2d5"
        )


async def card_rows(db: AsyncConnection, user_id: UUID) -> list[str]:
    result = await db.execute(
        text("SELECT concept_key FROM sessions WHERE user_id = :id AND concept_key IS NOT NULL"),
        {"id": user_id},
    )
    return list(result.scalars())


async def test_a_card_session_needs_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.post("/sessions/card", json=HANGING)).status_code == 401


async def test_an_unknown_card_is_404(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)

    response = await api.post("/sessions/card", json={"concept_key": "no-such-card"})

    assert response.status_code == 404


async def test_fewer_than_four_positions_is_empty_and_saves_nothing(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    await loose_moves(db, user_id, 3)

    response = await api.post("/sessions/card", json=HANGING)

    assert response.status_code == 200
    assert response.json()["status"] == "empty"
    assert response.json()["items"] == []
    assert await card_rows(db, user_id) == []


async def test_four_own_game_positions_make_a_card_session(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    await loose_moves(db, user_id, 5)

    first = (await api.post("/sessions/card", json=HANGING)).json()
    again = (await api.post("/sessions/card", json=HANGING)).json()

    assert first["status"] == "scheduled"
    assert [item["source"] for item in first["items"]] == ["user_game"] * 4
    assert all("hanging-piece" in item["concepts"] for item in first["items"])
    assert again["session_id"] == first["session_id"]
    assert await card_rows(db, user_id) == ["hanging-piece"]


async def test_puzzles_fill_after_own_games(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    await loose_moves(db, user_id, 2)
    await insert_puzzles(db, [loose_puzzle(index, 1200) for index in (2, 3, 4)])

    session = (await api.post("/sessions/card", json=HANGING)).json()

    sources = [item["source"] for item in session["items"]]
    assert sources == ["user_game", "user_game", "lichess_puzzle", "lichess_puzzle"]


async def test_the_daily_session_stays_beside_a_card_session(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    await loose_moves(db, user_id, 4)

    card = (await api.post("/sessions/card", json=HANGING)).json()
    daily = (await api.get("/sessions/today")).json()
    daily_again = (await api.get("/sessions/today")).json()

    assert daily["status"] == "scheduled"
    assert daily["session_id"] != card["session_id"]
    assert daily_again["session_id"] == daily["session_id"]


async def test_a_completed_card_session_is_one_hop_and_no_end_card(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    await loose_moves(db, user_id, 4)
    card = (await api.post("/sessions/card", json=HANGING)).json()
    session_id = card["session_id"]

    assert (await api.post(f"/sessions/{session_id}/start")).status_code == 200
    for item in card["items"]:
        await api.post(f"/sessions/{session_id}/attempts", json=attempt(item["item_id"]))
    assert (await api.post(f"/sessions/{session_id}/complete")).status_code == 200
    events = await db.execute(
        text("SELECT count(*) FROM events WHERE user_id = :id AND name = 'end_card'"),
        {"id": user_id},
    )
    repeat = (await api.post("/sessions/card", json=HANGING)).json()

    assert events.scalar_one() == 0
    assert (await api.get("/sessions/week")).json()["hops"] == 1
    assert (repeat["session_id"], repeat["status"]) == (session_id, "completed")


async def test_another_users_card_session_is_404(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    await loose_moves(db, user_id, 4)
    session_id = (await api.post("/sessions/card", json=HANGING)).json()["session_id"]
    await sign_in(db, api, "Hikaru")

    assert (await api.post(f"/sessions/{session_id}/start")).status_code == 404
