"""Name the idea after a solve (design row D21): the quiz, the met rule and both logs."""

from typing import Any
from uuid import UUID

import httpx
import pytest
from conftest import MemoryTodayCache, sign_in
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_session_progress import attempt, cards_of, started
from test_sessions_today import DAY, NOW, ready_user

from premove.concepts import naming
from premove.concepts.naming import NameArm
from premove.sessions.router import utc_now

pytestmark = pytest.mark.anyio

BACK_RANK = "6k1/5ppp/8/8/8/8/8/R5K1 w - -"
"""Ra8# shows mate in one and back-rank mate. The quiz asks for back-rank mate."""


@pytest.fixture
def at_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


def arm(monkeypatch: pytest.MonkeyPatch, name: NameArm) -> None:
    monkeypatch.setattr(naming, "name_arm", lambda _user: name)


async def back_rank_item(
    db: AsyncConnection, api: httpx.AsyncClient, cache: MemoryTodayCache
) -> tuple[str, str]:
    """Starts today's session and turns its first item into the back-rank mate."""
    session_id, items = await started(api)
    await db.execute(
        text("UPDATE items SET epd = :epd, solution_uci = :line, themes = '{}' WHERE id = :id"),
        {"epd": BACK_RANK, "line": ["a1a8"], "id": items[0]},
    )
    cache.entries.clear()
    return session_id, items[0]


async def events(db: AsyncConnection, user_id: UUID, name: str, item: str) -> list[dict[str, Any]]:
    result = await db.execute(
        text(
            "SELECT props FROM events WHERE user_id = :id AND name = :name"
            " AND props->>'item_id' = :item ORDER BY created_at, id"
        ),
        {"id": user_id, "name": name, "item": item},
    )
    return [row.props for row in result]


async def met(db: AsyncConnection, user_id: UUID) -> set[str]:
    return {key for key, _ in await cards_of(db, user_id)}


async def test_today_carries_the_quiz_in_the_name_arm_only(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    at_now: None,
    today_cache: MemoryTodayCache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm(monkeypatch, "name")
    await ready_user(db, api)
    _, item = await back_rank_item(db, api, today_cache)

    [first] = [
        i for i in (await api.get("/sessions/today")).json()["items"] if i["item_id"] == item
    ]
    arm(monkeypatch, "plain")
    [plain] = [
        i for i in (await api.get("/sessions/today")).json()["items"] if i["item_id"] == item
    ]

    quiz = first["name_quiz"]
    assert quiz["answer"] == "back-rank-mate"
    assert sorted(quiz["choices"]) == ["back-rank-mate", "double-check", "mate-in-2"]
    assert quiz["tell"] == naming.tell_apart("back-rank-mate", quiz["choices"])
    assert plain["name_quiz"] is None


async def test_the_name_arm_meets_the_asked_card_only_on_a_right_name(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    at_now: None,
    today_cache: MemoryTodayCache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm(monkeypatch, "name")
    user_id = await ready_user(db, api)
    session_id, item = await back_rank_item(db, api, today_cache)

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(item))

    assert "mate-in-1" in await met(db, user_id)
    assert "back-rank-mate" not in await met(db, user_id)
    assert await events(db, user_id, naming.SEEN_EVENT, item) == [
        {
            "session_id": session_id,
            "item_id": item,
            "day": DAY.isoformat(),
            "arm": "name",
            "concept_key": "back-rank-mate",
            "new": True,
            "correct": True,
            "skipped": False,
        }
    ]

    body = {"item_id": item, "picked": "back-rank-mate"}
    first = await api.post(f"/sessions/{session_id}/name", json=body)
    again = await api.post(f"/sessions/{session_id}/name", json=body | {"picked": "mate-in-2"})

    assert first.json() == {"right": True, "concept_key": "back-rank-mate"}
    assert again.json() == first.json()
    assert "back-rank-mate" in await met(db, user_id)
    [named] = await events(db, user_id, naming.NAMED_EVENT, item)
    assert (named["picked"], named["right"], named["arm"]) == ("back-rank-mate", True, "name")


async def test_a_wrong_name_leaves_the_asked_card_unmet(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    at_now: None,
    today_cache: MemoryTodayCache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm(monkeypatch, "name")
    user_id = await ready_user(db, api)
    session_id, item = await back_rank_item(db, api, today_cache)
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(item))

    response = await api.post(
        f"/sessions/{session_id}/name", json={"item_id": item, "picked": "double-check"}
    )

    assert response.json() == {"right": False, "concept_key": "back-rank-mate"}
    assert "back-rank-mate" not in await met(db, user_id)


async def test_the_plain_arm_meets_every_card_and_still_logs(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    at_now: None,
    today_cache: MemoryTodayCache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm(monkeypatch, "plain")
    user_id = await ready_user(db, api)
    session_id, item = await back_rank_item(db, api, today_cache)

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(item, correct=False))
    response = await api.post(
        f"/sessions/{session_id}/name", json={"item_id": item, "picked": "back-rank-mate"}
    )

    assert {"mate-in-1", "back-rank-mate"} <= await met(db, user_id)
    [seen] = await events(db, user_id, naming.SEEN_EVENT, item)
    assert (seen["arm"], seen["correct"]) == ("plain", False)
    assert response.status_code == 409


async def test_an_unsolved_item_or_a_foreign_pick_is_refused(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    at_now: None,
    today_cache: MemoryTodayCache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm(monkeypatch, "name")
    await ready_user(db, api)
    session_id, item = await back_rank_item(db, api, today_cache)
    url = f"/sessions/{session_id}/name"

    before = await api.post(url, json={"item_id": item, "picked": "back-rank-mate"})
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(item))
    foreign = await api.post(url, json={"item_id": item, "picked": "fork"})

    assert before.status_code == 409
    assert foreign.status_code == 422


async def test_another_users_session_reads_as_missing(
    db: AsyncConnection,
    api: httpx.AsyncClient,
    at_now: None,
    today_cache: MemoryTodayCache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    arm(monkeypatch, "name")
    await ready_user(db, api)
    session_id, item = await back_rank_item(db, api, today_cache)
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(item))
    await sign_in(db, api, "Hikaru")

    response = await api.post(
        f"/sessions/{session_id}/name", json={"item_id": item, "picked": "back-rank-mate"}
    )

    assert response.status_code == 404


async def test_naming_needs_sign_in(api: httpx.AsyncClient) -> None:
    response = await api.post(
        f"/sessions/{UUID(int=1)}/name", json={"item_id": str(UUID(int=2)), "picked": "fork"}
    )
    assert response.status_code == 401
