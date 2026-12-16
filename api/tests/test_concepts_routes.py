"""`GET /concepts`: the card library with the user's unlocks and counts per category."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from conftest import sign_in
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_games import account_of
from test_session_progress import attempt, started, tag_item
from test_session_store import insert_game, insert_game_item, insert_move, insert_session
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


# The card ladder (D9)

PLAYED = datetime(2026, 12, 10, 18, tzinfo=UTC)
# White to move. The black pawn on e4 attacks the knight on f3. Nd4 is safe.
THREAT = "4k3/8/8/8/4p3/5N2/8/4K3 w - -"
HELD_TEXT = "Move 14. Your knight on f3 was under attack. You played Nd4 and left no piece loose."


async def meet(db: AsyncConnection, user_id: UUID, key: str, at: datetime) -> None:
    await db.execute(
        text(
            "INSERT INTO user_concepts (user_id, concept_key, first_met_at) VALUES (:id, :key, :at)"
        ),
        {"id": user_id, "key": key, "at": at},
    )


async def solve(db: AsyncConnection, user_id: UUID, at: datetime, ply: int) -> None:
    """One correct attempt at `at` on a new item that shows the open-center card."""
    game = await insert_game(
        db, await account_of(db, user_id), at - timedelta(days=30, minutes=ply)
    )
    item = await insert_game_item(db, game, ply)
    await tag_item(db, str(item), "center:open")
    # One session per day is allowed. The attempt time sets the solve day, not the session.
    session = await insert_session(db, user_id, at.date() + timedelta(days=ply), [item])
    await db.execute(
        text(
            "INSERT INTO attempts (user_id, session_id, item_id, correct, hints_used, time_ms,"
            " created_at) VALUES (:user_id, :session_id, :item_id, true, 0, 9000, :at)"
        ),
        {"user_id": user_id, "session_id": session, "item_id": item, "at": at},
    )


async def held_game(
    db: AsyncConnection, user_id: UUID, played_at: datetime, *, rated: bool
) -> None:
    """A game whose move 14 holds the hanging-pieces cue, with its stored export line."""
    game = await insert_game(db, await account_of(db, user_id), played_at)
    await insert_move(db, game, 27, epd=THREAT, move="f3d4", classification="good")
    await db.execute(
        text(
            "INSERT INTO game_exports (key, body) SELECT game_key, :body FROM games WHERE id = :id"
        ),
        {"id": game, "body": json.dumps({"id": "g", "rated": rated})},
    )


async def test_a_new_user_has_no_steps(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api)

    body = (await api.get("/concepts")).json()

    assert all(c["step"] is None and c["moments"] == [] for c in body["cards"])
    assert [c["key"] for c in body["cards"] if c["game_step"]] == ["hanging-piece"]


async def test_three_solves_on_two_days_are_practised(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)
    await meet(db, user_id, "open-center", PLAYED - timedelta(days=5))
    await meet(db, user_id, "closed-center", PLAYED - timedelta(days=5))
    for ply, at in [
        (11, PLAYED),
        (13, PLAYED + timedelta(hours=1)),
        (15, PLAYED + timedelta(days=1)),
    ]:
        await solve(db, user_id, at, ply)

    body = (await api.get("/concepts")).json()

    open_center = card(body, "open-center")
    assert (open_center["step"], open_center["solves"], open_center["solve_days"]) == (
        "practised",
        3,
        2,
    )
    assert card(body, "closed-center")["step"] == "met"
    assert card(body, "fork")["step"] is None


async def test_a_receipt_in_a_rated_game_reaches_the_top_step(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)
    await meet(db, user_id, "hanging-piece", PLAYED - timedelta(days=1))
    await held_game(db, user_id, PLAYED, rated=True)

    body = (await api.get("/concepts")).json()

    hanging = card(body, "hanging-piece")
    assert hanging["step"] == "seen"
    assert hanging["moments"] == [
        {
            "played_at": PLAYED.isoformat().replace("+00:00", "Z"),
            "speed": "blitz",
            "text": HELD_TEXT,
        }
    ]


async def test_a_receipt_in_a_casual_game_stays_below_the_top_step(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)
    await meet(db, user_id, "hanging-piece", PLAYED - timedelta(days=1))
    await held_game(db, user_id, PLAYED, rated=False)

    hanging = card((await api.get("/concepts")).json(), "hanging-piece")

    assert (hanging["step"], hanging["moments"]) == ("met", [])


async def test_a_game_before_the_card_was_met_does_not_count(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)
    await meet(db, user_id, "hanging-piece", PLAYED + timedelta(days=1))
    await held_game(db, user_id, PLAYED, rated=True)

    assert card((await api.get("/concepts")).json(), "hanging-piece")["step"] == "met"


async def test_another_users_receipt_does_not_count(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    other = await sign_in(db, api, "Hikaru")
    await meet(db, other, "hanging-piece", PLAYED - timedelta(days=1))
    await held_game(db, other, PLAYED + timedelta(hours=2), rated=True)
    user_id = await sign_in(db, api)
    await meet(db, user_id, "hanging-piece", PLAYED - timedelta(days=1))

    assert card((await api.get("/concepts")).json(), "hanging-piece")["step"] == "met"
