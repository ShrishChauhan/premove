"""Why check before the answer (row G4): the arm on today's items and the stored attempts."""

from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection
from test_session_progress import attempt, started
from test_sessions_today import NOW, ready_user

from premove.sessions import why_check
from premove.sessions.router import utc_now
from premove.sessions.schemas import WhyArm

pytestmark = pytest.mark.anyio


@pytest.fixture
def at_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


def arm(monkeypatch: pytest.MonkeyPatch, name: WhyArm) -> None:
    monkeypatch.setattr(why_check, "why_arm", lambda _user, _item: name)


async def stored(db: AsyncConnection, session_id: str) -> list[tuple[Any, Any]]:
    result = await db.execute(
        text("SELECT why_arm, why_right FROM attempts WHERE session_id = :id ORDER BY created_at"),
        {"id": session_id},
    )
    return [(row.why_arm, row.why_right) for row in result]


async def test_today_carries_the_arm_on_each_puzzle(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "on")
    await ready_user(db, api)

    items = (await api.get("/sessions/today")).json()["items"]

    assert items
    assert {item["why_arm"] for item in items} == {"on"}


async def test_the_on_arm_stores_the_arm_and_the_pick(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "on")
    await ready_user(db, api)
    session_id, items = await started(api)

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0], why_check="right"))
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[1], why_check="wrong"))

    assert await stored(db, session_id) == [("on", True), ("on", False)]


async def test_the_off_arm_stores_the_arm_only(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "off")
    await ready_user(db, api)
    session_id, items = await started(api)

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0], why_check="unpicked"))

    assert await stored(db, session_id) == [("off", None)]


async def test_a_pick_that_does_not_match_the_arm_stores_nothing(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "off")
    await ready_user(db, api)
    session_id, items = await started(api)

    response = await api.post(
        f"/sessions/{session_id}/attempts", json=attempt(items[0], why_check="right")
    )

    assert response.status_code == 201
    assert await stored(db, session_id) == [(None, None)]


async def test_no_check_stores_nothing(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    arm(monkeypatch, "on")
    await ready_user(db, api)
    session_id, items = await started(api)

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    assert await stored(db, session_id) == [(None, None)]


async def test_an_unknown_pick_is_rejected(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)
    session_id, items = await started(api)

    response = await api.post(
        f"/sessions/{session_id}/attempts", json=attempt(items[0], why_check="maybe")
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("arm_value", "right", "check"),
    [
        ("both", None, "ck_attempts_why_arm_known"),
        ("off", True, "ck_attempts_why_right_on_arm"),
        ("on", None, "ck_attempts_why_right_on_arm"),
    ],
)
async def test_the_checks_reject_a_bad_pair(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    at_now: None,
    arm_value: str,
    right: bool | None,
    check: str,
) -> None:
    await ready_user(db, api)
    session_id, items = await started(api)
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    with pytest.raises(IntegrityError, match=check):
        await db.execute(
            text("UPDATE attempts SET why_arm = :arm, why_right = :right WHERE session_id = :id"),
            {"arm": arm_value, "right": right, "id": session_id},
        )
