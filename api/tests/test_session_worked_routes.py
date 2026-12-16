"""Watch the first one (design row D23): the example on today's item and the `worked_item` log."""

from datetime import timedelta

import httpx
import pytest
from conftest import MemoryTodayCache
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_games import account_of
from test_session_naming_routes import BACK_RANK, events, met
from test_session_progress import attempt, started
from test_session_store import insert_game
from test_sessions_today import DAY, NOW, ready_user

from premove.concepts import naming, worked
from premove.concepts.naming import FOUND
from premove.concepts.worked import WorkedArm
from premove.sessions.router import utc_now

pytestmark = pytest.mark.anyio

WATCHED = {"correct": False, "skipped": True, "worked": "watched"}
"""The body of a watched example: a skip with no hint."""


@pytest.fixture
def at_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


def arm(monkeypatch: pytest.MonkeyPatch, value: WorkedArm) -> None:
    monkeypatch.setattr(worked, "worked_arm", lambda _user, _key: value)


async def back_rank_items(
    db: AsyncConnection, api: httpx.AsyncClient, cache: MemoryTodayCache
) -> tuple[str, list[str]]:
    """Starts today's session and turns its first two items into back-rank mate puzzles."""
    session_id, items = await started(api)
    for item in items[:2]:
        await db.execute(
            text(
                "UPDATE items SET epd = :epd, solution_uci = :line, themes = '{}',"
                " kind = 'puzzle' WHERE id = :id"
            ),
            {"epd": BACK_RANK, "line": ["a1a8"], "id": item},
        )
    cache.entries.clear()
    return session_id, items


async def worked_of(api: httpx.AsyncClient, item: str) -> object:
    [found] = [
        i for i in (await api.get("/sessions/today")).json()["items"] if i["item_id"] == item
    ]
    return found["worked"]


async def test_today_carries_the_example_on_the_first_item_in_the_example_arm(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    at_now: None,
    today_cache: MemoryTodayCache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm(monkeypatch, "example")
    await ready_user(db, api)
    _, items = await back_rank_items(db, api, today_cache)

    first, second = await worked_of(api, items[0]), await worked_of(api, items[1])
    arm(monkeypatch, "plain")

    assert first == {"concept_key": "back-rank-mate", "idea": FOUND["back-rank-mate"]}
    assert second is None
    assert await worked_of(api, items[0]) is None


async def test_a_watched_example_logs_and_meets_nothing_then_the_next_item_is_the_users(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    at_now: None,
    today_cache: MemoryTodayCache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm(monkeypatch, "example")
    monkeypatch.setattr(naming, "name_arm", lambda _user: "name")
    user_id = await ready_user(db, api)
    session_id, items = await back_rank_items(db, api, today_cache)
    url = f"/sessions/{session_id}/attempts"

    await api.post(url, json=attempt(items[0], **WATCHED))

    assert await met(db, user_id) == set()
    assert await events(db, user_id, naming.SEEN_EVENT, items[0]) == []
    assert await events(db, user_id, worked.EVENT, items[0]) == [
        {
            "session_id": session_id,
            "item_id": items[0],
            "day": DAY.isoformat(),
            "arm": "example",
            "concept_key": "back-rank-mate",
            "n": 1,
            "mode": "watched",
            "correct": False,
            "skipped": True,
        }
    ]
    assert await worked_of(api, items[1]) is None

    await api.post(url, json=attempt(items[1]))

    [second] = await events(db, user_id, worked.EVENT, items[1])
    assert (second["n"], second["mode"], second["correct"]) == (2, "played", True)
    assert "mate-in-1" in await met(db, user_id)


async def test_the_plain_arm_plays_the_first_item_and_logs_it(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    at_now: None,
    today_cache: MemoryTodayCache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm(monkeypatch, "plain")
    monkeypatch.setattr(naming, "name_arm", lambda _user: "plain")
    user_id = await ready_user(db, api)
    session_id, items = await back_rank_items(db, api, today_cache)

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0], **WATCHED))

    [first] = await events(db, user_id, worked.EVENT, items[0])
    assert (first["arm"], first["n"], first["mode"]) == ("plain", 1, "played")


async def test_a_rating_above_the_band_gives_no_example_and_no_log(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    at_now: None,
    today_cache: MemoryTodayCache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm(monkeypatch, "example")
    user_id = await ready_user(db, api)
    await insert_game(db, await account_of(db, user_id), NOW - timedelta(days=2), rating=2000)
    session_id, items = await back_rank_items(db, api, today_cache)

    assert await worked_of(api, items[0]) is None
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))
    assert await events(db, user_id, worked.EVENT, items[0]) == []
