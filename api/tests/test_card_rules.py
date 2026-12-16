"""Your rule in your words (design row D17): the offer, the ask, the save and the quote."""

from datetime import timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from conftest import MemoryTodayCache, sign_in
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection
from test_concepts_routes import PLAYED, card, meet, solve
from test_session_progress import attempt, started, tag_item
from test_sessions_today import NOW, ready_user

from premove.concepts.match import CARD_KEYS
from premove.concepts.rules import rule_arm, rule_props
from premove.sessions.router import utc_now

pytestmark = pytest.mark.anyio


@pytest.fixture
def at_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


KEY = "open-center"
"""The card the `solve` helper practises. A `center:open` tag shows it."""


async def practise(db: AsyncConnection, user_id: UUID, solves: int = 3) -> None:
    """Meets the card, then solves it in earlier sessions on 2 days."""
    await meet(db, user_id, KEY, PLAYED - timedelta(days=5))
    for ply, at in [
        (11, PLAYED),
        (13, PLAYED + timedelta(hours=1)),
        (15, PLAYED + timedelta(days=1)),
    ][:solves]:
        await solve(db, user_id, at, ply)


async def events(db: AsyncConnection, user_id: UUID, name: str) -> list[dict[str, Any]]:
    result = await db.execute(
        text("SELECT props FROM events WHERE user_id = :id AND name = :name ORDER BY created_at"),
        {"id": user_id, "name": name},
    )
    return [row.props for row in result]


async def offered_at(db: AsyncConnection, user_id: UUID) -> Any:
    result = await db.execute(
        text(
            "SELECT rule_offered_at FROM user_concepts WHERE user_id = :id AND concept_key = :key"
        ),
        {"id": user_id, "key": KEY},
    )
    return result.scalar_one()


def key_in(user_id: UUID, arm: str) -> str:
    return next(key for key in CARD_KEYS if rule_arm(user_id, key) == arm)


# The offer, in save_attempt


async def test_a_correct_attempt_on_a_practised_card_offers_its_rule_once(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    await practise(db, user_id)
    session_id, items = await started(api)
    await tag_item(db, items[0], "center:open")
    await tag_item(db, items[1], "center:open")

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[1], correct=False))

    arm = rule_arm(user_id, KEY)
    session, first, second = UUID(session_id), UUID(items[0]), UUID(items[1])
    assert await events(db, user_id, "rule_prompt") == [rule_props(arm, session, first, KEY)]
    assert await offered_at(db, user_id) is not None
    assert await events(db, user_id, "rule_retest") == [
        rule_props(arm, session, second, KEY) | {"correct": False, "skipped": False}
    ]


async def test_a_card_not_yet_practised_is_not_offered(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    await practise(db, user_id, solves=2)
    session_id, items = await started(api)
    await tag_item(db, items[0], "center:open")

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    assert await events(db, user_id, "rule_prompt") == []
    assert await offered_at(db, user_id) is None


async def test_a_wrong_attempt_is_not_offered(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    await practise(db, user_id)
    session_id, items = await started(api)
    await tag_item(db, items[0], "center:open")

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0], correct=False))

    assert await events(db, user_id, "rule_prompt") == []
    assert await events(db, user_id, "rule_retest") == []


# The ask and the quote, in GET /sessions/today


async def test_today_asks_in_the_prompt_arm_until_the_card_is_offered(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, today_cache: MemoryTodayCache
) -> None:
    user_id = await ready_user(db, api)
    await practise(db, user_id)
    session_id, items = await started(api)
    await tag_item(db, items[0], "center:open")
    today_cache.entries.clear()

    first = (await api.get("/sessions/today")).json()["items"]
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))
    after = (await api.get("/sessions/today")).json()["items"]

    expected = KEY if rule_arm(user_id, KEY) == "prompt" else None
    assert first[0]["rule_ask"] == expected
    assert after[0]["rule_ask"] is None


async def test_today_quotes_a_saved_rule(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, today_cache: MemoryTodayCache
) -> None:
    user_id = await ready_user(db, api)
    await meet(db, user_id, KEY, PLAYED)
    await db.execute(
        text(
            "UPDATE user_concepts SET rule_text = 'Open lines, then attack.',"
            " rule_saved_at = :at WHERE user_id = :id"
        ),
        {"id": user_id, "at": PLAYED},
    )
    _, items = await started(api)
    await tag_item(db, items[0], "center:open")
    today_cache.entries.clear()

    body = (await api.get("/sessions/today")).json()["items"]

    assert body[0]["rule_quote"] == {
        "concept_key": KEY,
        "text": "Open lines, then attack.",
        "saved_at": PLAYED.isoformat().replace("+00:00", "Z"),
    }


# PUT /concepts/{key}/rule


async def test_a_saved_rule_is_cleaned_and_shown_on_the_card(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)
    key = key_in(user_id, "prompt")
    await meet(db, user_id, key, PLAYED)

    response = await api.put(f"/concepts/{key}/rule", json={"text": "  <b>Check</b>\n first "})

    assert response.status_code == 200
    saved = response.json()
    assert saved["text"] == "<b>Check</b> first"
    body = (await api.get("/concepts")).json()
    assert card(body, key)["rule"] == saved
    assert all(c["rule"] is None for c in body["cards"] if c["key"] != key)


async def test_a_second_save_replaces_the_rule(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)
    key = key_in(user_id, "prompt")
    await meet(db, user_id, key, PLAYED)

    await api.put(f"/concepts/{key}/rule", json={"text": "First."})
    await api.put(f"/concepts/{key}/rule", json={"text": "Second."})

    assert card((await api.get("/concepts")).json(), key)["rule"]["text"] == "Second."


async def test_a_rule_for_a_card_not_met_is_404(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)

    response = await api.put(f"/concepts/{key_in(user_id, 'prompt')}/rule", json={"text": "x"})

    assert response.status_code == 404


async def test_a_rule_in_the_none_arm_is_409(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)
    key = key_in(user_id, "none")
    await meet(db, user_id, key, PLAYED)

    response = await api.put(f"/concepts/{key}/rule", json={"text": "x"})

    assert response.status_code == 409


@pytest.mark.parametrize("rule", ["", "   ", "x" * 141])
async def test_an_empty_or_long_rule_is_422(
    db: AsyncConnection, api: httpx.AsyncClient, rule: str
) -> None:
    user_id = await sign_in(db, api)
    key = key_in(user_id, "prompt")
    await meet(db, user_id, key, PLAYED)

    response = await api.put(f"/concepts/{key}/rule", json={"text": rule})

    assert response.status_code == 422


async def test_the_export_holds_the_rule(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)
    key = key_in(user_id, "prompt")
    await meet(db, user_id, key, PLAYED)
    await api.put(f"/concepts/{key}/rule", json={"text": "Count the defenders."})

    body = (await api.get("/me/export")).json()

    assert [row["rule_text"] for row in body["user_concepts"]] == ["Count the defenders."]


async def test_the_database_refuses_a_rule_without_a_date(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)
    await meet(db, user_id, KEY, PLAYED)

    with pytest.raises(IntegrityError, match="ck_user_concepts_rule_dated"):
        await db.execute(
            text("UPDATE user_concepts SET rule_text = 'x' WHERE user_id = :id"), {"id": user_id}
        )
