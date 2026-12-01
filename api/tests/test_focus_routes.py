"""Focus routes: the home status, the check-in turns and the save. Real database."""

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from conftest import MemoryTodayCache, sign_in
from fastapi import FastAPI
from session_builders import CAPTURE, WHITE_POSITIONS
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_games import account_of
from test_session_store import counted, insert_focus, insert_game, insert_move
from test_sessions_today import DAY, KOLKATA_DAY, NOW, add_puzzles, set_up

from premove.focus import LABELS, confirm_text, evidence_text, offer_text
from premove.focus.store import focus_status
from premove.focus.templates import ASK, NO_GAMES
from premove.profile.training_settings import known_timezones, zone_links
from premove.sessions.router import utc_now
from premove.sessions.schemas import TodayEntry

pytestmark = pytest.mark.anyio

ROUTES = [("GET", "/focus"), ("GET", "/focus/check-in"), ("PUT", "/focus")]
BODY = {"focus": "better_move"}


@pytest.fixture
def clock(app: FastAPI) -> list[datetime]:
    """The instant the routes see. A test moves it by replacing the first entry."""
    now = [NOW]
    app.dependency_overrides[utc_now] = lambda: now[0]
    return now


async def ready(db: AsyncConnection, api: httpx.AsyncClient, timezone: str = "UTC") -> UUID:
    user_id = await sign_in(db, api)
    await set_up(db, user_id, timezone=timezone)
    return user_id


async def add_blunders(db: AsyncConnection, user_id: UUID, count: int) -> None:
    """One analyzed game with `count` blunders. Each counts as better_move and which_blunder."""
    game_id = await insert_game(db, await account_of(db, user_id), NOW - timedelta(hours=1))
    for i in range(count):
        await insert_move(db, game_id, 2 * i + 1, epd=CAPTURE, classification="blunder")


async def focus_rows(db: AsyncConnection, user_id: UUID) -> list[Any]:
    result = await db.execute(
        text(
            "SELECT focus, source, misses, starts_on, ends_on FROM user_focus"
            " WHERE user_id = :user_id ORDER BY agreed_at, id"
        ),
        {"user_id": user_id},
    )
    return list(result)


# Every route


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_focus_routes_need_sign_in(api: httpx.AsyncClient, method: str, path: str) -> None:
    response = await api.request(method, path, json=BODY)

    assert response.status_code == 401


@pytest.mark.parametrize(("method", "path"), ROUTES)
async def test_focus_routes_need_setup(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime], method: str, path: str
) -> None:
    await sign_in(db, api)

    response = await api.request(method, path, json=BODY)

    assert (response.status_code, response.json()) == (409, {"detail": "Setup not done"})


async def test_every_known_timezone_exists_in_postgres(db: AsyncConnection) -> None:
    # `GET /focus` computes the local day in Postgres. A zone it lacks would raise a 500.
    stored = {zone_links().get(name, name) for name in known_timezones()}
    postgres = set((await db.execute(text("SELECT name FROM pg_timezone_names"))).scalars())

    assert sorted(stored - postgres) == []


# GET /focus


async def test_no_focus_is_due(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    await ready(db, api)

    response = await api.get("/focus")

    assert (response.status_code, response.json()) == (200, {"due": True, "active": None})


async def test_an_active_focus_shows_label_and_end(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    user_id = await ready(db, api)
    await insert_focus(db, user_id, "conversion", DAY - timedelta(days=2), NOW)

    response = await api.get("/focus")

    assert response.json() == {
        "due": False,
        "active": {
            "kind": "conversion",
            "label": LABELS["conversion"],
            "ends_on": (DAY + timedelta(days=4)).isoformat(),
        },
    }


async def test_an_expired_or_foreign_focus_is_due(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    other = await sign_in(db, api, "Hikaru")
    await insert_focus(db, other, "conversion", DAY, NOW)
    # Signs in last, so the client's cookie is this user's.
    user_id = await ready(db, api)
    await insert_focus(db, user_id, "conversion", DAY - timedelta(days=7), NOW)

    assert (await api.get("/focus")).json()["due"] is True


async def test_the_local_day_follows_the_timezone(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    # At NOW it is still Nov 24 in UTC and already Nov 25 in Kolkata.
    user_id = await ready(db, api, timezone="Asia/Kolkata")
    await insert_focus(db, user_id, "conversion", KOLKATA_DAY, NOW)

    assert (await api.get("/focus")).json()["active"]["kind"] == "conversion"
    await db.execute(text("UPDATE users SET timezone = 'UTC' WHERE id = :id"), {"id": user_id})
    assert (await api.get("/focus")).json()["due"] is True


async def test_focus_status_runs_one_query(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await ready(db, api)
    await insert_focus(db, user_id, "conversion", DAY, NOW)

    with counted(db) as statements:
        status = await focus_status(db, user_id, NOW)

    assert status.active is not None
    assert len(statements) == 1


# GET /focus/check-in


async def test_check_in_proposes_a_kind_with_two_misses(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    user_id = await ready(db, api)
    await add_blunders(db, user_id, 2)

    body = (await api.get("/focus/check-in")).json()

    assert (body["state"], body["games"], body["due"], body["active"]) == ("propose", 1, True, None)
    assert [(p["kind"], p["misses"]) for p in body["proposals"]] == [
        ("better_move", 2),
        ("which_blunder", 2),
    ]
    assert body["propose_text"] == [evidence_text("better_move", 2, 1), offer_text("better_move")]
    assert body["ask_text"] == [ASK]
    assert [c["kind"] for c in body["choices"]] == [
        "conversion",
        "better_move",
        "which_blunder",
        "anything_here",
    ]


async def test_check_in_asks_without_games(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    await ready(db, api)

    body = (await api.get("/focus/check-in")).json()

    assert (body["state"], body["games"], body["proposals"]) == ("ask", 0, [])
    assert body["ask_text"] == [NO_GAMES, ASK]


async def test_check_in_counts_the_analyzed_games(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    user_id = await ready(db, api)
    account_id = await account_of(db, user_id)
    for hours in range(1, 4):
        await insert_move(db, await insert_game(db, account_id, NOW - timedelta(hours=hours)), 1)
    await insert_game(db, account_id, NOW - timedelta(hours=5), analyzed=False)

    assert (await api.get("/focus/check-in")).json()["games"] == 3


async def test_check_in_matches_the_focus_status(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    user_id = await ready(db, api, timezone="Asia/Kolkata")
    await insert_focus(db, user_id, "anything_here", KOLKATA_DAY, NOW)

    status = (await api.get("/focus")).json()
    body = (await api.get("/focus/check-in")).json()

    assert (body["due"], body["active"]) == (status["due"], status["active"])
    assert body["active"]["kind"] == "anything_here"


# PUT /focus


async def test_saving_the_top_kind_is_proposed(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    today_cache: MemoryTodayCache,
) -> None:
    user_id = await ready(db, api)
    await add_blunders(db, user_id, 3)
    today_cache.entries[user_id] = cached_entry()

    response = await api.put("/focus", json={"focus": "better_move"})

    ends_on = DAY + timedelta(days=6)
    assert response.status_code == 201
    assert response.json() == {
        "kind": "better_move",
        "label": LABELS["better_move"],
        "source": "proposed",
        "starts_on": DAY.isoformat(),
        "ends_on": ends_on.isoformat(),
        "confirm": confirm_text("better_move", ends_on),
    }
    assert [tuple(r) for r in await focus_rows(db, user_id)] == [
        ("better_move", "proposed", 3, DAY, ends_on)
    ]
    assert user_id not in today_cache.entries


@pytest.mark.parametrize(
    ("focus", "source", "misses"),
    [("which_blunder", "alternative", 3), ("conversion", "chosen", 0)],
)
async def test_saving_another_kind_records_its_source(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    focus: str,
    source: str,
    misses: int,
) -> None:
    user_id = await ready(db, api)
    await add_blunders(db, user_id, 3)

    response = await api.put("/focus", json={"focus": focus})

    assert (response.status_code, response.json()["source"]) == (201, source)
    assert [(r.source, r.misses) for r in await focus_rows(db, user_id)] == [(source, misses)]


async def test_an_unranked_kind_with_misses_is_chosen(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    user_id = await ready(db, api)
    await add_blunders(db, user_id, 1)

    await api.put("/focus", json={"focus": "better_move"})

    assert [(r.source, r.misses) for r in await focus_rows(db, user_id)] == [("chosen", 1)]


async def test_the_save_starts_on_the_local_day(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    await ready(db, api, timezone="Asia/Kolkata")

    body = (await api.put("/focus", json=BODY)).json()

    assert body["starts_on"] == KOLKATA_DAY.isoformat()
    assert body["ends_on"] == (KOLKATA_DAY + timedelta(days=6)).isoformat()


async def test_an_unknown_focus_is_refused(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    user_id = await ready(db, api)

    response = await api.put("/focus", json={"focus": "endgames"})

    assert response.status_code == 422
    assert await focus_rows(db, user_id) == []


async def test_a_double_tap_saves_once(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    clock: list[datetime],
    today_cache: MemoryTodayCache,
) -> None:
    """Two sequential PUTs on the shared rollback connection.

    This proves the repeat rule, not the row lock. The lock only matters for parallel saves.
    """
    user_id = await ready(db, api)

    first = await api.put("/focus", json=BODY)
    today_cache.entries[user_id] = cached_entry()
    second = await api.put("/focus", json=BODY)

    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json() == first.json()
    assert len(await focus_rows(db, user_id)) == 1
    # The repeat writes nothing, so the cached session stays.
    assert user_id in today_cache.entries


async def test_a_repeat_on_a_later_day_keeps_the_week(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    user_id = await ready(db, api)
    first = (await api.put("/focus", json=BODY)).json()

    clock[0] = NOW + timedelta(days=2)
    response = await api.put("/focus", json=BODY)

    assert response.status_code == 200
    assert response.json()["ends_on"] == first["ends_on"] == (DAY + timedelta(days=6)).isoformat()
    assert len(await focus_rows(db, user_id)) == 1


async def test_a_change_then_a_change_back_adds_rows(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    user_id = await ready(db, api)

    codes = [
        (await api.put("/focus", json={"focus": kind})).status_code
        for kind in ("better_move", "conversion", "better_move")
    ]

    assert codes == [201, 201, 201]
    assert [r.focus for r in await focus_rows(db, user_id)] == [
        "better_move",
        "conversion",
        "better_move",
    ]
    assert (await api.get("/focus")).json()["active"]["kind"] == "better_move"


async def test_todays_session_follows_the_saved_focus(
    db: AsyncConnection, api: httpx.AsyncClient, clock: list[datetime]
) -> None:
    user_id = await ready(db, api)
    await add_puzzles(db)
    game_id = await insert_game(db, await account_of(db, user_id), NOW - timedelta(hours=1))
    for ply, (epd, move, best) in enumerate(WHITE_POSITIONS, start=1):
        # Each blunder with a quiet best move counts as which_blunder and anything_here.
        await insert_move(
            db, game_id, 2 * ply - 1, epd=epd, move=move, best=best, classification="blunder"
        )

    await api.put("/focus", json={"focus": "which_blunder"})
    body = (await api.get("/sessions/today")).json()

    own_core = [
        item["kind"]
        for item in body["items"]
        if item["role"] == "core" and item["source"] == "user_game"
    ]
    assert own_core
    assert set(own_core) == {"which_blunder"}


def cached_entry() -> TodayEntry:
    return TodayEntry(day=DAY, session_id=None, status="scheduled", items=[], timezone="UTC")
