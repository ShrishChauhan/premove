"""How sure? (design row D20): the arm on today's session, the logged attempts, calibration."""

import json
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import sign_in
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_session_progress import attempt, started
from test_sessions_today import DAY, NOW, ready_user

from premove.sessions import how_sure
from premove.sessions.router import utc_now
from premove.sessions.schemas import HowSureArm

pytestmark = pytest.mark.anyio


@pytest.fixture
def at_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


def arm(monkeypatch: pytest.MonkeyPatch, name: HowSureArm) -> None:
    monkeypatch.setattr(how_sure, "how_sure_arm", lambda _user: name)


async def events(db: AsyncConnection, user_id: UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        text(
            "SELECT props FROM events WHERE user_id = :id AND name = 'how_sure'"
            " ORDER BY created_at, id"
        ),
        {"id": user_id},
    )
    return [row.props for row in result]


async def confidences(db: AsyncConnection, session_id: str) -> list[str | None]:
    result = await db.execute(
        text("SELECT confidence FROM attempts WHERE session_id = :id ORDER BY created_at, id"),
        {"id": session_id},
    )
    return [row.confidence for row in result]


async def test_today_carries_the_arm_inside_the_trial(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "sure")
    await ready_user(db, api)

    assert (await api.get("/sessions/today")).json()["how_sure"] == "sure"


async def test_the_sure_arm_stores_the_confidence_and_logs_one_event(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "sure")
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    body = attempt(items[0], correct=False, confidence="sure")

    await api.post(f"/sessions/{session_id}/attempts", json=body)
    await api.post(f"/sessions/{session_id}/attempts", json=body)

    assert await confidences(db, session_id) == ["sure"]
    assert await events(db, user_id) == [
        {
            "session_id": session_id,
            "item_id": items[0],
            "day": DAY.isoformat(),
            "arm": "sure",
            "confidence": "sure",
        }
    ]


async def test_the_plain_arm_stores_no_confidence_and_still_logs(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "plain")
    user_id = await ready_user(db, api)
    session_id, items = await started(api)

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0], confidence="guess"))

    assert await confidences(db, session_id) == [None]
    [props] = await events(db, user_id)
    assert (props["arm"], props["confidence"]) == ("plain", None)


async def test_an_untouched_toggle_stores_null_and_logs_null(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "sure")
    user_id = await ready_user(db, api)
    session_id, items = await started(api)

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0], correct=False))

    assert await confidences(db, session_id) == [None]
    [props] = await events(db, user_id)
    assert (props["arm"], props["confidence"]) == ("sure", None)


async def test_no_arm_and_no_event_after_the_21_day_trial(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "sure")
    user_id = await ready_user(db, api)
    first: dict[str, str | None] = {"session_id": str(uuid4()), "item_id": str(uuid4())}
    first |= {"arm": "sure", "day": (DAY - timedelta(days=21)).isoformat(), "confidence": None}
    await db.execute(
        text(
            "INSERT INTO events (user_id, name, props) VALUES (:id, 'how_sure', CAST(:props AS jsonb))"
        ),
        {"id": user_id, "props": json.dumps(first)},
    )

    assert (await api.get("/sessions/today")).json()["how_sure"] is None
    session_id, items = await started(api)
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0], confidence="sure"))

    assert await confidences(db, session_id) == [None]
    assert len(await events(db, user_id)) == 1


async def test_calibration_counts_the_users_own_unskipped_answers(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "sure")
    await ready_user(db, api)
    session_id, items = await started(api)
    bodies = [
        attempt(items[0], confidence="sure"),
        attempt(items[1], correct=False, confidence="sure"),
        attempt(items[2], confidence="guess"),
        attempt(items[3], correct=False, skipped=True, confidence="sure"),
        attempt(items[4]),
    ]
    for body in bodies:
        await api.post(f"/sessions/{session_id}/attempts", json=body)

    assert (await api.get("/sessions/calibration")).json() == {
        "answers": 3,
        "sure": 2,
        "sure_right": 1,
    }
    await sign_in(db, api, "Hikaru")
    assert (await api.get("/sessions/calibration")).json() == {
        "answers": 0,
        "sure": 0,
        "sure_right": 0,
    }


async def test_calibration_needs_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.get("/sessions/calibration")).status_code == 401
