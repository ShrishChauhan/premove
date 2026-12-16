"""`GET` and `PUT /push/reminder`: the on and off control and the fade ask (design row D14)."""

from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
import pytest
from conftest import sign_in
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_push_cues import add_subscription
from test_schema_training import insert_item

from premove.sessions.router import utc_now

pytestmark = pytest.mark.anyio

URL = "/push/reminder"
ZONE = "Asia/Kolkata"
TODAY = date(2026, 12, 10)
# 20:00 in Kolkata, after today's 19:30 cue. Earlier than any real `now()` the log writes.
NOW = datetime(2026, 12, 10, 14, 30, tzinfo=UTC)
ON = {"on": True, "ask_to_stop": False}
OFF = {"on": False, "ask_to_stop": False}
ASK = {"on": True, "ask_to_stop": True}


@pytest.fixture(autouse=True)
def clock(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


def tap(choice: str, source: str = "control") -> dict[str, str]:
    return {"choice": choice, "source": source}


async def set_up(db: AsyncConnection, user_id: UUID, *, subscribed: bool = True) -> None:
    await db.execute(
        text("UPDATE users SET timezone = :tz WHERE id = :id"), {"tz": ZONE, "id": user_id}
    )
    await db.execute(
        text(
            "INSERT INTO training_settings (user_id, cue_time, session_minutes, weekly_target)"
            " VALUES (:user_id, :cue, 10, 4)"
        ),
        {"user_id": user_id, "cue": time(19, 30)},
    )
    if subscribed:
        await add_subscription(db, user_id)


async def early_days(db: AsyncConnection, user_id: UUID, days: int, hour: int = 19) -> None:
    """One session per local day ending today, its first attempt started at `hour`:00."""
    item = await insert_item(db)
    for back in range(days):
        day = TODAY - timedelta(days=back)
        session: UUID = (
            await db.execute(
                text(
                    "INSERT INTO sessions (user_id, scheduled_for, status, item_ids, item_roles)"
                    " VALUES (:user_id, :day, 'started', :items, ARRAY['core']) RETURNING id"
                ),
                {"user_id": user_id, "day": day, "items": [item]},
            )
        ).scalar_one()
        # Saved 9 s after the start: the start is `created_at - time_ms`.
        started = datetime(day.year, day.month, day.day, hour, tzinfo=ZoneInfo(ZONE))
        await db.execute(
            text(
                "INSERT INTO attempts (user_id, session_id, item_id, correct, hints_used, time_ms,"
                " created_at) VALUES (:user_id, :session_id, :item_id, true, 0, 9000, :at)"
            ),
            {
                "user_id": user_id,
                "session_id": session,
                "item_id": item,
                "at": started + timedelta(seconds=9),
            },
        )


async def choices(db: AsyncConnection, user_id: UUID) -> list[tuple[Any, ...]]:
    result = await db.execute(
        text(
            "SELECT choice, source FROM reminder_choices WHERE user_id = :id ORDER BY chosen_at, id"
        ),
        {"id": user_id},
    )
    return [tuple(row) for row in result]


@pytest.mark.parametrize("method", ["GET", "PUT"])
async def test_needs_sign_in(api: httpx.AsyncClient, method: str) -> None:
    response = await api.request(method, URL, json=tap("off"))
    assert response.status_code == 401


async def test_on_by_default(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api)

    response = await api.get(URL)

    assert response.status_code == 200
    assert response.json() == ON


async def test_off_then_on(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)

    assert (await api.put(URL, json=tap("off"))).json() == OFF
    assert (await api.get(URL)).json() == OFF
    assert (await api.put(URL, json=tap("on"))).json() == ON
    assert await choices(db, user_id) == [("off", "control"), ("on", "control")]


async def test_a_tap_that_changes_nothing_logs_nothing(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)

    await api.put(URL, json=tap("on"))
    await api.put(URL, json=tap("off"))
    await api.put(URL, json=tap("off"))

    assert await choices(db, user_id) == [("off", "control")]


@pytest.mark.parametrize(
    "body",
    [
        tap("keep"),
        tap("on", "fade"),
        tap("maybe"),
        tap("off", "email"),
        {"choice": "off", "source": "control", "extra": 1},
    ],
)
async def test_refuses_choices_the_source_does_not_offer(
    db: AsyncConnection, api: httpx.AsyncClient, body: dict[str, Any]
) -> None:
    user_id = await sign_in(db, api)

    assert (await api.put(URL, json=body)).status_code == 422
    assert await choices(db, user_id) == []


async def test_five_early_days_ask_to_stop(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)
    await set_up(db, user_id)
    await early_days(db, user_id, 5)

    assert (await api.get(URL)).json() == ASK


async def test_four_early_days_do_not_ask(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)
    await set_up(db, user_id)
    await early_days(db, user_id, 4)

    assert (await api.get(URL)).json() == ON


async def test_starts_after_the_cue_do_not_ask(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)
    await set_up(db, user_id)
    await early_days(db, user_id, 5, hour=20)

    assert (await api.get(URL)).json() == ON


async def test_no_ask_without_a_subscription(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)
    await set_up(db, user_id, subscribed=False)
    await early_days(db, user_id, 5)

    assert (await api.get(URL)).json() == ON


async def test_stop_from_the_ask_turns_off(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)
    await set_up(db, user_id)
    await early_days(db, user_id, 5)

    assert (await api.put(URL, json=tap("off", "fade"))).json() == OFF
    assert await choices(db, user_id) == [("off", "fade")]


async def test_keep_waits_for_new_days(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)
    await set_up(db, user_id)
    await early_days(db, user_id, 5)

    assert (await api.put(URL, json=tap("keep", "fade"))).json() == ON
    assert (await api.get(URL)).json() == ON
    assert await choices(db, user_id) == [("keep", "fade")]
