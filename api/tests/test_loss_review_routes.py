"""Loss review (row G13): the offer on `GET /games/strips` and `POST /sessions/loss-review`."""

from datetime import timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from conftest import make_test_settings, sign_in
from fastapi import FastAPI
from session_builders import WHITE_POSITIONS
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_games import account_of
from test_session_progress import attempt
from test_session_store import cp, insert_game, insert_move
from test_sessions_today import NOW, ready_user

from premove.sessions import loss_review_store
from premove.sessions import router as sessions_router
from premove.sessions.loss_review import ReviewArm
from premove.sessions.router import utc_now
from premove.settings import get_settings

pytestmark = pytest.mark.anyio


@pytest.fixture
def at_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


def use(app: FastAPI, monkeypatch: pytest.MonkeyPatch, arm: ReviewArm, flag: bool = True) -> None:
    settings = make_test_settings().model_copy(update={"loss_review_enabled": flag})
    app.dependency_overrides[get_settings] = lambda: settings
    monkeypatch.setattr(loss_review_store, "review_arm", lambda _: arm)
    monkeypatch.setattr(sessions_router, "review_arm", lambda _: arm)


async def lost_game(db: AsyncConnection, user_id: UUID, result: str = "loss") -> UUID:
    """The user's newest game, with two mistakes. Ply 9 drops more."""
    game_id = await insert_game(db, await account_of(db, user_id), NOW - timedelta(hours=1))
    await db.execute(
        text("UPDATE games SET result = :r WHERE id = :id"), {"r": result, "id": game_id}
    )
    epd, move, best = WHITE_POSITIONS[1]
    await insert_move(db, game_id, 5, epd=epd, move=move, best=best, after=cp(-100))
    await insert_move(db, game_id, 9, after=cp(-400))
    return game_id


async def offers(db: AsyncConnection, user_id: UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        text("SELECT props FROM events WHERE user_id = :id AND name = 'loss_review_offer'"),
        {"id": user_id},
    )
    return list(result.scalars())


def review(game_id: UUID) -> dict[str, str]:
    return {"game_id": str(game_id)}


async def test_the_review_needs_sign_in(api: httpx.AsyncClient) -> None:
    response = await api.post("/sessions/loss-review", json={"game_id": str(UUID(int=1))})
    assert response.status_code == 401


async def test_the_review_arm_gets_the_offer_and_logs_it_once(
    db: AsyncConnection, api: httpx.AsyncClient, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    use(app, monkeypatch, "review")
    user_id = await ready_user(db, api)
    game_id = await lost_game(db, user_id)

    first = (await api.get("/games/strips")).json()
    again = (await api.get("/games/strips")).json()

    assert first["review"] == {"game_id": str(game_id)}
    assert again["review"] == first["review"]
    [props] = await offers(db, user_id)
    assert props["arm"] == "review"
    assert (props["flag"], props["shown"], props["ply"]) == (True, True, 9)
    assert props["game_id"] == str(game_id)


async def test_the_control_arm_logs_and_gets_no_offer(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    at_now: None,
) -> None:
    use(app, monkeypatch, "control")
    user_id = await ready_user(db, api)
    game_id = await lost_game(db, user_id)

    strips = (await api.get("/games/strips")).json()
    posted = await api.post("/sessions/loss-review", json=review(game_id))

    assert strips["review"] is None
    assert posted.status_code == 404
    [props] = await offers(db, user_id)
    assert (props["arm"], props["flag"], props["shown"]) == ("control", True, False)


async def test_the_flag_off_hides_the_offer_and_still_logs(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    at_now: None,
) -> None:
    use(app, monkeypatch, "review", flag=False)
    user_id = await ready_user(db, api)
    game_id = await lost_game(db, user_id)

    strips = (await api.get("/games/strips")).json()
    posted = await api.post("/sessions/loss-review", json=review(game_id))

    assert strips["review"] is None
    assert posted.status_code == 404
    [props] = await offers(db, user_id)
    assert (props["arm"], props["flag"], props["shown"]) == ("review", False, False)


async def test_a_win_gets_no_offer_and_no_review(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    at_now: None,
) -> None:
    use(app, monkeypatch, "review")
    user_id = await ready_user(db, api)
    game_id = await lost_game(db, user_id, result="win")

    strips = (await api.get("/games/strips")).json()
    posted = await api.post("/sessions/loss-review", json=review(game_id))

    assert strips["review"] is None
    assert posted.status_code == 404
    assert await offers(db, user_id) == []


async def test_another_users_game_is_404(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    at_now: None,
) -> None:
    use(app, monkeypatch, "review")
    other = await sign_in(db, api, "Hikaru")
    game_id = await lost_game(db, other)
    await ready_user(db, api)

    assert (await api.post("/sessions/loss-review", json=review(game_id))).status_code == 404


async def test_the_review_plays_the_critical_moments_and_ends_the_offer(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    at_now: None,
) -> None:
    use(app, monkeypatch, "review")
    user_id = await ready_user(db, api)
    game_id = await lost_game(db, user_id)

    session = (await api.post("/sessions/loss-review", json=review(game_id))).json()
    repeat = (await api.post("/sessions/loss-review", json=review(game_id))).json()
    session_id = session["session_id"]
    assert session["status"] == "scheduled"
    assert len(session["items"]) == 2
    assert repeat["session_id"] == session_id

    assert (await api.post(f"/sessions/{session_id}/start")).status_code == 200
    for item in session["items"]:
        await api.post(f"/sessions/{session_id}/attempts", json=attempt(item["item_id"]))
    assert (await api.post(f"/sessions/{session_id}/complete")).status_code == 200

    keys = await db.execute(
        text("SELECT concept_key FROM sessions WHERE user_id = :id"), {"id": user_id}
    )
    end_cards = await db.execute(
        text("SELECT count(*) FROM events WHERE user_id = :id AND name = 'end_card'"),
        {"id": user_id},
    )
    assert list(keys.scalars()) == [f"loss-review:{game_id}"]
    assert end_cards.scalar_one() == 0
    assert (await api.get("/games/strips")).json()["review"] is None
