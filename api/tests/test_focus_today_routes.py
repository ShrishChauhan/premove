"""Today's focus routes (design row D13): the offer, the arms and the pick. Real database."""

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from conftest import MemoryTodayCache, sign_in
from fastapi import FastAPI
from session_builders import WHITE_POSITIONS
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_focus_routes import add_blunders, cached_entry, ready
from test_games import account_of
from test_session_store import insert_focus, insert_game, insert_move
from test_sessions_today import DAY, NOW, add_puzzles, age_session

from premove.focus import LABELS, evidence_text
from premove.focus.today import TRIAL_DAYS, Arm
from premove.sessions.router import utc_now

pytestmark = pytest.mark.anyio

ROUTES = [("GET", "/focus/today"), ("PUT", "/focus/today")]
PICK = {"focus": "better_move"}


@pytest.fixture
def clock(app: FastAPI) -> list[datetime]:
    """The instant the routes see."""
    now = [NOW]
    app.dependency_overrides[utc_now] = lambda: now[0]
    return now


def arm_is(monkeypatch: pytest.MonkeyPatch, arm: Arm) -> None:
    monkeypatch.setattr("premove.focus.router.assign_arm", lambda _: arm)


async def offer_rows(db: AsyncConnection, user_id: UUID) -> list[Any]:
    result = await db.execute(
        text(
            "SELECT day, arm, pick, other, chosen, chosen_at IS NOT NULL AS timed"
            " FROM focus_offers WHERE user_id = :user_id ORDER BY day"
        ),
        {"user_id": user_id},
    )
    return [tuple(row) for row in result]


async def add_offer(db: AsyncConnection, user_id: UUID, day: Any) -> None:
    await db.execute(
        text(
            "INSERT INTO focus_offers (user_id, day, arm, pick, other, reason)"
            " VALUES (:user_id, :day, 'choice', 'conversion', 'better_move', 'r')"
        ),
        {"user_id": user_id, "day": day},
    )


# Every route


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_today_routes_need_sign_in(api: httpx.AsyncClient, method: str, path: str) -> None:
    response = await api.request(method, path, json=PICK)

    assert response.status_code == 401


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_today_routes_need_setup(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime], method: str, path: str
) -> None:
    await sign_in(db, api)

    response = await api.request(method, path, json=PICK)

    assert (response.status_code, response.json()) == (409, {"detail": "Setup not done"})


# GET /focus/today


async def test_no_evidence_gives_no_offer(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    user_id = await ready(db, api)
    await add_blunders(db, user_id, 1)

    response = await api.get("/focus/today")

    assert (response.status_code, response.json()) == (200, {"offer": None})
    assert await offer_rows(db, user_id) == []


async def test_a_weekly_focus_hides_the_offer(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    user_id = await ready(db, api)
    await add_blunders(db, user_id, 3)
    await insert_focus(db, user_id, "conversion", DAY, NOW)

    assert (await api.get("/focus/today")).json() == {"offer": None}
    assert await offer_rows(db, user_id) == []


async def test_the_choice_arm_offers_two_themes(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm_is(monkeypatch, "choice")
    user_id = await ready(db, api)
    # Each blunder counts as better_move and which_blunder. Round order breaks the tie.
    await add_blunders(db, user_id, 3)

    response = await api.get("/focus/today")

    assert response.json() == {
        "offer": {
            "day": DAY.isoformat(),
            "arm": "choice",
            "pick": {"kind": "better_move", "label": LABELS["better_move"]},
            "other": {"kind": "which_blunder", "label": LABELS["which_blunder"]},
            "reason": evidence_text("better_move", 3, 1),
            "chosen": None,
        }
    }
    assert await offer_rows(db, user_id) == [
        (DAY, "choice", "better_move", "which_blunder", None, False)
    ]


async def test_the_assigned_arm_sets_the_pick_and_drops_the_cache(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
    today_cache: MemoryTodayCache,
) -> None:
    arm_is(monkeypatch, "assigned")
    user_id = await ready(db, api)
    await add_blunders(db, user_id, 3)
    today_cache.entries[user_id] = cached_entry()

    offer = (await api.get("/focus/today")).json()["offer"]

    assert (offer["arm"], offer["chosen"]) == ("assigned", "better_move")
    assert await offer_rows(db, user_id) == [
        (DAY, "assigned", "better_move", "which_blunder", "better_move", True)
    ]
    assert user_id not in today_cache.entries


async def test_a_second_open_reads_the_stored_offer(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm_is(monkeypatch, "choice")
    user_id = await ready(db, api)
    await add_blunders(db, user_id, 3)
    first = (await api.get("/focus/today")).json()
    # A newer game with more blunders. Its own time keeps its provider game id unique.
    game_id = await insert_game(db, await account_of(db, user_id), NOW - timedelta(minutes=30))
    for i in range(4):
        await insert_move(db, game_id, 2 * i + 1, classification="blunder")

    assert (await api.get("/focus/today")).json() == first
    assert len(await offer_rows(db, user_id)) == 1


async def test_the_trial_holds_on_day_14(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm_is(monkeypatch, "choice")
    user_id = await ready(db, api)
    await add_blunders(db, user_id, 3)
    await add_offer(db, user_id, DAY - timedelta(days=TRIAL_DAYS - 1))

    assert (await api.get("/focus/today")).json()["offer"] is not None


async def test_the_trial_ends_after_14_days(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    user_id = await ready(db, api)
    await add_blunders(db, user_id, 3)
    await add_offer(db, user_id, DAY - timedelta(days=TRIAL_DAYS))

    assert (await api.get("/focus/today")).json() == {"offer": None}
    assert len(await offer_rows(db, user_id)) == 1


# PUT /focus/today


async def test_a_pick_without_an_offer_is_404(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    await ready(db, api)

    response = await api.put("/focus/today", json=PICK)

    assert (response.status_code, response.json()) == (404, {"detail": "No offer today"})


async def test_the_assigned_arm_refuses_a_pick(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm_is(monkeypatch, "assigned")
    user_id = await ready(db, api)
    await add_blunders(db, user_id, 3)
    await api.get("/focus/today")

    response = await api.put("/focus/today", json={"focus": "which_blunder"})

    assert response.status_code == 409
    assert (await offer_rows(db, user_id))[0][4] == "better_move"


async def test_a_theme_not_offered_is_422(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm_is(monkeypatch, "choice")
    user_id = await ready(db, api)
    await add_blunders(db, user_id, 3)
    await api.get("/focus/today")

    response = await api.put("/focus/today", json={"focus": "conversion"})

    assert (response.status_code, response.json()) == (
        422,
        {"detail": "That theme is not on offer"},
    )


async def test_the_choice_arm_saves_and_changes_the_pick(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
    today_cache: MemoryTodayCache,
) -> None:
    arm_is(monkeypatch, "choice")
    user_id = await ready(db, api)
    await add_blunders(db, user_id, 3)
    await api.get("/focus/today")
    await api.put("/focus/today", json={"focus": "better_move"})
    today_cache.entries[user_id] = cached_entry()

    response = await api.put("/focus/today", json={"focus": "which_blunder"})

    assert response.status_code == 200
    assert response.json()["offer"]["chosen"] == "which_blunder"
    assert await offer_rows(db, user_id) == [
        (DAY, "choice", "better_move", "which_blunder", "which_blunder", True)
    ]
    assert user_id not in today_cache.entries


async def test_a_pick_after_the_session_starts_is_409(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm_is(monkeypatch, "choice")
    user_id = await ready(db, api)
    await add_puzzles(db)
    await add_blunders(db, user_id, 3)
    await api.get("/focus/today")
    session = (await api.get("/sessions/today")).json()
    await api.post(f"/sessions/{session['session_id']}/start")

    response = await api.put("/focus/today", json={"focus": "which_blunder"})

    assert (response.status_code, response.json()) == (
        409,
        {"detail": "Today's session has started"},
    )
    assert (await offer_rows(db, user_id))[0][4] is None


async def test_the_picked_theme_rebuilds_an_unstarted_session(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm_is(monkeypatch, "choice")
    user_id = await ready(db, api)
    await add_puzzles(db)
    game_id = await insert_game(db, await account_of(db, user_id), NOW - timedelta(hours=1))
    for ply, (epd, move, best) in enumerate(WHITE_POSITIONS, start=1):
        # Each blunder with a quiet best move counts as which_blunder and anything_here.
        await insert_move(
            db, game_id, 2 * ply - 1, epd=epd, move=move, best=best, classification="blunder"
        )
    offer = (await api.get("/focus/today")).json()["offer"]
    before = (await api.get("/sessions/today")).json()
    # The test runs in one transaction, so `now()` never moves. Age the build instead.
    await age_session(db, UUID(before["session_id"]))

    await api.put("/focus/today", json={"focus": offer["other"]["kind"]})
    after = (await api.get("/sessions/today")).json()

    assert offer["other"]["kind"] == "anything_here"
    assert after["session_id"] != before["session_id"]
    own_core = {
        item["kind"]
        for item in after["items"]
        if item["role"] == "core" and item["source"] == "user_game"
    }
    assert own_core == {"anything_here"}
