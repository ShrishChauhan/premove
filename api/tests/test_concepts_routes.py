"""`GET /concepts`: the card library with the user's unlocks and counts per category."""

from typing import Any

import httpx
import pytest
from conftest import sign_in
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_session_progress import attempt, started, tag_item
from test_sessions_today import ready_user

from premove.concepts.match import CARD_KEYS

pytestmark = pytest.mark.anyio


def counts(body: dict[str, Any]) -> list[tuple[str, int, int]]:
    return [(c["category"], c["unlocked"], c["available"]) for c in body["categories"]]


def card(body: dict[str, Any], key: str) -> dict[str, Any]:
    found: dict[str, Any]
    (found,) = [c for c in body["cards"] if c["key"] == key]
    return found


async def test_concepts_need_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.get("/concepts")).status_code == 401


async def test_a_new_user_sees_every_card_locked(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)

    response = await api.get("/concepts")

    assert response.status_code == 200
    body = response.json()
    assert counts(body) == [
        ("tactics", 0, 10),
        ("middlegame", 0, 2),
        ("endgame", 0, 0),
        ("practical", 0, 3),
    ]
    assert [c["key"] for c in body["cards"]] == list(CARD_KEYS)
    assert not any(c["unlocked"] or c["first_met_at"] for c in body["cards"])


async def test_a_tactics_card_shows_its_example_in_san_from_the_solver_side(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)

    body = (await api.get("/concepts")).json()

    # Lichess puzzle 0E8ZZ: White plays Ne5, and Black mates with Qxg2.
    assert card(body, "mate-in-1")["example_san"] == ["Qxg2#"]
    assert card(body, "open-center")["example_san"] is None


async def test_a_played_attempt_shows_as_unlocked(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await ready_user(db, api)
    session_id, items = await started(api)
    await tag_item(db, items[0], "center:open", "time:rushed-critical")
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    body = (await api.get("/concepts")).json()

    assert counts(body) == [
        ("tactics", 0, 10),
        ("middlegame", 1, 2),
        ("endgame", 0, 0),
        ("practical", 1, 3),
    ]
    assert card(body, "open-center")["unlocked"] is True
    assert card(body, "open-center")["first_met_at"] is not None
    assert card(body, "closed-center")["unlocked"] is False


async def test_another_users_unlocks_stay_hidden(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    other = await sign_in(db, api, "Hikaru")
    await db.execute(
        text("INSERT INTO user_concepts (user_id, concept_key) VALUES (:id, 'fork')"),
        {"id": other},
    )
    await sign_in(db, api)

    body = (await api.get("/concepts")).json()

    assert card(body, "fork")["unlocked"] is False
    assert counts(body)[0] == ("tactics", 0, 10)
