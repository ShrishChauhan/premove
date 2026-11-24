import logging
from collections.abc import Iterator
from datetime import timedelta
from typing import Any
from uuid import uuid4

import httpx
import pytest
from conftest import DEAD_VALKEY_URL, MemoryTodayCache, sign_in
from fastapi import FastAPI
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_games import account_of, add_game, upload_body
from test_sessions_today import DAY, NOW, ready_user, set_up

from premove.sessions.cache import connect, get_today_cache
from premove.sessions.router import utc_now
from premove.sessions.schemas import TodayEntry

pytestmark = pytest.mark.anyio


@pytest.fixture
def at_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


@pytest.fixture
def statements(db: AsyncConnection) -> Iterator[list[str]]:
    """The SQL text of every statement the test connection runs."""
    seen: list[str] = []

    def record(_conn: Any, _cursor: Any, statement: str, *_args: Any) -> None:
        seen.append(statement)

    event.listen(db.sync_connection, "before_cursor_execute", record)
    yield seen
    event.remove(db.sync_connection, "before_cursor_execute", record)


def reads_sessions(seen: list[str]) -> bool:
    return any("FROM sessions" in statement for statement in seen)


async def test_a_hit_skips_the_session_query(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    at_now: None,
    today_cache: MemoryTodayCache,
    statements: list[str],
) -> None:
    user_id = await ready_user(db, api)
    first = (await api.get("/sessions/today")).json()
    assert user_id in today_cache.entries
    statements.clear()

    second = (await api.get("/sessions/today")).json()

    assert second == first
    assert not reads_sessions(statements)


async def test_another_local_day_is_a_miss(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    at_now: None,
    today_cache: MemoryTodayCache,
    statements: list[str],
) -> None:
    user_id = await ready_user(db, api)
    yesterday = TodayEntry(
        day=DAY - timedelta(days=1),
        session_id=uuid4(),
        status="scheduled",
        items=[],
        timezone="UTC",
    )
    await today_cache.put(user_id, yesterday)
    statements.clear()

    body = (await api.get("/sessions/today")).json()

    assert body["day"] == DAY.isoformat()
    assert reads_sessions(statements)
    assert today_cache.entries[user_id].day == DAY


async def test_the_empty_case_is_not_cached(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, today_cache: MemoryTodayCache
) -> None:
    user_id = await sign_in(db, api)
    await set_up(db, user_id)

    assert (await api.get("/sessions/today")).json()["status"] == "empty"
    assert user_id not in today_cache.entries


async def test_an_upload_drops_the_entry(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, today_cache: MemoryTodayCache
) -> None:
    user_id = await ready_user(db, api)
    game = await add_game(db, await account_of(db, user_id), "cache001")
    await api.get("/sessions/today")

    upload = await api.post(f"/games/{game}/analysis", json=upload_body([]))

    assert upload.status_code == 201
    assert user_id not in today_cache.entries


async def test_a_repeat_upload_keeps_the_entry(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, today_cache: MemoryTodayCache
) -> None:
    user_id = await ready_user(db, api)
    game = await add_game(db, await account_of(db, user_id), "cache002")
    await api.post(f"/games/{game}/analysis", json=upload_body([]))
    await api.get("/sessions/today")

    repeat = await api.post(f"/games/{game}/analysis", json=upload_body([]))

    assert repeat.status_code == 200
    assert user_id in today_cache.entries


async def test_a_settings_change_drops_the_entry(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, today_cache: MemoryTodayCache
) -> None:
    user_id = await ready_user(db, api)
    await api.get("/sessions/today")

    response = await api.put(
        "/training-settings",
        json={
            "cue_time": "08:00",
            "session_minutes": 5,
            "weekly_target": 4,
            "timezone": "Asia/Kolkata",
        },
    )

    assert response.status_code == 200
    assert user_id not in today_cache.entries


async def test_valkey_errors_act_as_a_miss(caplog: pytest.LogCaptureFixture) -> None:
    cache = connect(DEAD_VALKEY_URL)
    user_id = uuid4()
    entry = TodayEntry(day=DAY, session_id=uuid4(), status="scheduled", items=[], timezone="UTC")
    try:
        with caplog.at_level(logging.WARNING, logger="premove.sessions.cache"):
            assert await cache.get(user_id) is None
            await cache.put(user_id, entry)
            await cache.drop(user_id)
    finally:
        await cache.close()

    assert len(caplog.records) == 3


async def test_a_dead_valkey_still_serves_the_session(
    db: AsyncConnection, api: httpx.AsyncClient, app: FastAPI, at_now: None
) -> None:
    cache = connect(DEAD_VALKEY_URL)
    app.dependency_overrides[get_today_cache] = lambda: cache
    await ready_user(db, api)
    try:
        response = await api.get("/sessions/today")
    finally:
        await cache.close()

    assert response.status_code == 200
    assert response.json()["status"] == "scheduled"
    rows = await db.execute(text("SELECT count(*) FROM sessions"))
    assert rows.scalar_one() == 1
