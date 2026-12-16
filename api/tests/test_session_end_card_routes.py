"""End on a solve, tomorrow's question (design row D18): the logged end card and the next open."""

import json
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import sign_in
from fastapi import FastAPI
from session_builders import CAPTURE
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_games import account_of
from test_session_progress import attempt, started
from test_session_store import insert_game, insert_move
from test_sessions_today import DAY, NOW, ready_user

from premove.sessions import end_card
from premove.sessions.router import utc_now
from premove.sessions.schemas import EndArm

pytestmark = pytest.mark.anyio

QUESTION = (
    "Move 5 of a recent game. A check, capture or promotion was better than your move. Which one?"
)


@pytest.fixture
def at_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


def arm(monkeypatch: pytest.MonkeyPatch, name: EndArm) -> None:
    monkeypatch.setattr(end_card, "end_card_arm", lambda _user: name)


async def completed(db: AsyncConnection, api: httpx.AsyncClient, user_id: UUID) -> str:
    """Plays today's puzzle session, adds a fresh game mistake at ply 9, then completes."""
    session_id, items = await started(api)
    game_id = await insert_game(db, await account_of(db, user_id), NOW - timedelta(hours=1))
    await insert_move(db, game_id, 9)
    for item_id in items:
        await api.post(f"/sessions/{session_id}/attempts", json=attempt(item_id))
    assert (await api.post(f"/sessions/{session_id}/complete")).status_code == 200
    return session_id


async def end_cards(db: AsyncConnection, user_id: UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        text(
            "SELECT props FROM events WHERE user_id = :id AND name = 'end_card'"
            " ORDER BY created_at, id"
        ),
        {"id": user_id},
    )
    return [row.props for row in result]


async def test_the_card_arm_logs_tomorrows_item_and_shows_it(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "card")
    user_id = await ready_user(db, api)
    session_id = await completed(db, api, user_id)

    [props] = await end_cards(db, user_id)
    response = await api.get(f"/sessions/{session_id}/end-card")

    assert props["item_id"] is not None
    assert props == {
        "session_id": session_id,
        "day": DAY.isoformat(),
        "arm": "card",
        "item_id": props["item_id"],
        "question": QUESTION,
    }
    assert response.status_code == 200
    assert response.json() == {
        "arm": "card",
        "tomorrow": {"epd": CAPTURE, "question": QUESTION},
        "ask_rating": end_card.asks_rating(UUID(session_id)),
    }


async def test_the_plain_arm_logs_no_item_and_shows_no_position(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "plain")
    user_id = await ready_user(db, api)
    session_id = await completed(db, api, user_id)

    [props] = await end_cards(db, user_id)
    response = await api.get(f"/sessions/{session_id}/end-card")

    assert (props["arm"], props["item_id"], props["question"]) == ("plain", None, None)
    assert response.json() == {
        "arm": "plain",
        "tomorrow": None,
        "ask_rating": end_card.asks_rating(UUID(session_id)),
    }


async def test_a_repeat_complete_logs_nothing_more(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "card")
    user_id = await ready_user(db, api)
    session_id = await completed(db, api, user_id)

    assert (await api.post(f"/sessions/{session_id}/complete")).status_code == 200
    assert len(await end_cards(db, user_id)) == 1


async def test_no_end_card_after_the_14_day_trial(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "card")
    user_id = await ready_user(db, api)
    first = {"session_id": str(uuid4()), "day": (DAY - timedelta(days=14)).isoformat()}
    await db.execute(
        text(
            "INSERT INTO events (user_id, name, props) VALUES (:id, 'end_card', CAST(:props AS jsonb))"
        ),
        {"id": user_id, "props": json.dumps(first | {"arm": "card", "item_id": None})},
    )
    session_id = await completed(db, api, user_id)

    assert len(await end_cards(db, user_id)) == 1
    assert (await api.get(f"/sessions/{session_id}/end-card")).status_code == 404


async def test_another_users_end_card_is_404(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "card")
    user_id = await ready_user(db, api)
    session_id = await completed(db, api, user_id)
    await sign_in(db, api, "Hikaru")

    assert (await api.get(f"/sessions/{session_id}/end-card")).status_code == 404


async def test_the_end_card_needs_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.get(f"/sessions/{uuid4()}/end-card")).status_code == 401


async def test_the_next_open_starts_on_the_item_until_it_is_played(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    app: FastAPI,
    at_now: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm(monkeypatch, "card")
    user_id = await ready_user(db, api)
    await completed(db, api, user_id)
    [props] = await end_cards(db, user_id)
    app.dependency_overrides[utc_now] = lambda: NOW + timedelta(days=1)

    body = (await api.get("/sessions/today")).json()

    first = body["items"][0]
    assert (first["item_id"], first["role"], first["kind"]) == (
        props["item_id"],
        "warm_up",
        "better_move",
    )
    assert body["left_off"] == {"item_id": props["item_id"], "question": QUESTION}

    session_id = body["session_id"]
    assert (await api.post(f"/sessions/{session_id}/start")).status_code == 200
    played = attempt(props["item_id"], correct=False)
    assert (await api.post(f"/sessions/{session_id}/attempts", json=played)).status_code == 201

    assert (await api.get("/sessions/today")).json()["left_off"] is None


# Design row D18b: the end rating.


def ask(monkeypatch: pytest.MonkeyPatch, asked: bool) -> None:
    monkeypatch.setattr(end_card, "asks_rating", lambda _session: asked)


async def ratings(db: AsyncConnection, user_id: UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        text(
            "SELECT props FROM events WHERE user_id = :id AND name = 'end_rating'"
            " ORDER BY created_at, id"
        ),
        {"id": user_id},
    )
    return [row.props for row in result]


async def test_a_picked_session_saves_one_rating_with_the_arm(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "plain")
    ask(monkeypatch, True)
    user_id = await ready_user(db, api)
    session_id = await completed(db, api, user_id)
    url = f"/sessions/{session_id}/end-rating"

    assert (await api.get(f"/sessions/{session_id}/end-card")).json()["ask_rating"] is True
    assert (await api.post(url, json={"rating": "hard"})).status_code == 204
    assert (await api.post(url, json={"rating": "good"})).status_code == 204

    assert await ratings(db, user_id) == [
        {"session_id": session_id, "day": DAY.isoformat(), "arm": "plain", "rating": "hard"}
    ]
    assert (await api.get(f"/sessions/{session_id}/end-card")).json()["ask_rating"] is False


async def test_a_session_not_picked_refuses_a_rating(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "card")
    ask(monkeypatch, False)
    user_id = await ready_user(db, api)
    session_id = await completed(db, api, user_id)

    response = await api.post(f"/sessions/{session_id}/end-rating", json={"rating": "good"})

    assert response.status_code == 409
    assert await ratings(db, user_id) == []


async def test_a_session_without_an_end_card_or_another_users_is_404(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "card")
    ask(monkeypatch, True)
    user_id = await ready_user(db, api)
    session_id = await completed(db, api, user_id)
    body = {"rating": "fine"}

    assert (await api.post(f"/sessions/{uuid4()}/end-rating", json=body)).status_code == 404
    await sign_in(db, api, "Hikaru")
    assert (await api.post(f"/sessions/{session_id}/end-rating", json=body)).status_code == 404
    assert await ratings(db, user_id) == []


async def test_the_end_rating_needs_sign_in(api: httpx.AsyncClient) -> None:
    response = await api.post(f"/sessions/{uuid4()}/end-rating", json={"rating": "good"})
    assert response.status_code == 401
