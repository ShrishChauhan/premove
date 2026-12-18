"""Session progress routes (D5 part 1): start, attempts and complete."""

from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import MemoryTodayCache, make_test_settings, sign_in
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_games import account_of, add_game, upload_body
from test_sessions_today import NOW, age_session, ready_user

from premove.sessions.ghost import ghost_arm, ghost_props
from premove.sessions.human_hint import hint_arm, hint_props
from premove.sessions.play_it_out import play_arm, play_props
from premove.sessions.punish import punish_arm, punish_props
from premove.sessions.router import utc_now
from premove.sessions.schemas import AttemptBody, PlayItOutSent
from premove.settings import get_settings

pytestmark = pytest.mark.anyio


@pytest.fixture
def at_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


def attempt(item_id: str, **overrides: Any) -> dict[str, Any]:
    """An attempt body: a first-try solve in 12 seconds."""
    return {
        "item_id": item_id,
        "correct": True,
        "hints_used": 0,
        "time_ms": 12_000,
        "skipped": False,
    } | overrides


async def today(api: httpx.AsyncClient) -> tuple[str, list[str]]:
    """Opens today's session. Returns its id and item ids in play order."""
    body = (await api.get("/sessions/today")).json()
    return body["session_id"], [item["item_id"] for item in body["items"]]


async def started(api: httpx.AsyncClient) -> tuple[str, list[str]]:
    session_id, items = await today(api)
    assert (await api.post(f"/sessions/{session_id}/start")).status_code == 200
    return session_id, items


async def session_row(db: AsyncConnection, session_id: str) -> Any:
    result = await db.execute(
        text("SELECT status, completed_at FROM sessions WHERE id = :id"), {"id": session_id}
    )
    return result.one()


async def attempt_rows(db: AsyncConnection, session_id: str) -> list[Any]:
    result = await db.execute(
        text(
            "SELECT user_id, item_id, correct, hints_used, time_ms, skipped FROM attempts"
            " WHERE session_id = :id ORDER BY created_at"
        ),
        {"id": session_id},
    )
    return list(result)


# Start


async def test_start_marks_the_session_started_and_drops_the_cache(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, today_cache: MemoryTodayCache
) -> None:
    user_id = await ready_user(db, api)
    session_id, _ = await today(api)
    assert user_id in today_cache.entries

    response = await api.post(f"/sessions/{session_id}/start")

    assert response.status_code == 200
    assert response.json() == {"session_id": session_id, "status": "started"}
    assert (await session_row(db, session_id)).status == "started"
    assert user_id not in today_cache.entries


async def test_a_second_start_returns_started(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)
    session_id, _ = await started(api)

    response = await api.post(f"/sessions/{session_id}/start")

    assert response.status_code == 200
    assert response.json()["status"] == "started"


async def test_start_of_another_users_session_is_404(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)
    session_id, _ = await today(api)
    await sign_in(db, api, "Hikaru")

    response = await api.post(f"/sessions/{session_id}/start")

    assert response.status_code == 404
    assert (await session_row(db, session_id)).status == "scheduled"


async def test_start_of_a_missing_session_is_404(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)

    assert (await api.post(f"/sessions/{uuid4()}/start")).status_code == 404


async def test_start_of_a_completed_session_is_409(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)
    session_id, _ = await today(api)
    await db.execute(
        text("UPDATE sessions SET status = 'completed', completed_at = now() WHERE id = :id"),
        {"id": session_id},
    )

    assert (await api.post(f"/sessions/{session_id}/start")).status_code == 409


@pytest.mark.parametrize("route", ["start", "attempts", "complete"])
async def test_progress_routes_need_sign_in(api: httpx.AsyncClient, route: str) -> None:
    response = await api.post(f"/sessions/{uuid4()}/{route}", json=attempt(str(uuid4())))

    assert response.status_code == 401


# Attempts


async def test_an_attempt_is_saved_as_sent(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    body = attempt(items[0], correct=False, hints_used=2, time_ms=45_500)

    response = await api.post(f"/sessions/{session_id}/attempts", json=body)

    assert response.status_code == 201
    assert response.json() == {"session_id": session_id, "status": "started"}
    rows = await attempt_rows(db, session_id)
    assert [tuple(row) for row in rows] == [(user_id, UUID(items[0]), False, 2, 45_500, False)]


async def test_a_skip_is_saved_as_not_correct(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)
    session_id, items = await started(api)
    body = attempt(items[0], correct=False, skipped=True)

    assert (await api.post(f"/sessions/{session_id}/attempts", json=body)).status_code == 201
    (row,) = await attempt_rows(db, session_id)
    assert (row.correct, row.skipped) == (False, True)


async def test_a_repeat_attempt_keeps_the_first_row(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)
    session_id, items = await started(api)
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    repeat = await api.post(
        f"/sessions/{session_id}/attempts", json=attempt(items[0], correct=False, hints_used=3)
    )

    assert repeat.status_code == 200
    (row,) = await attempt_rows(db, session_id)
    assert (row.correct, row.hints_used) == (True, 0)


async def test_an_item_outside_the_session_is_422(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)
    session_id, _ = await started(api)

    response = await api.post(f"/sessions/{session_id}/attempts", json=attempt(str(uuid4())))

    assert response.status_code == 422
    assert await attempt_rows(db, session_id) == []


async def test_an_attempt_before_start_is_409(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)
    session_id, items = await today(api)

    response = await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    assert response.status_code == 409


async def test_an_attempt_on_another_users_session_is_404(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)
    session_id, items = await started(api)
    await sign_in(db, api, "Hikaru")

    response = await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    assert response.status_code == 404
    assert await attempt_rows(db, session_id) == []


@pytest.mark.parametrize(
    "overrides",
    [
        # A skip is never correct.
        {"skipped": True},
        # A hint before the solve makes it not correct, as on Lichess.
        {"hints_used": 1},
        {"hints_used": 3},
        {"correct": False, "hints_used": 4},
        {"correct": False, "time_ms": -1},
        {"correct": False, "time_ms": 3_600_001},
        # c9 PR A: a score is a share of a solve.
        {"score": 1.5},
        {"score": -0.1},
        {"correct": False, "score": 0.5},
    ],
)
async def test_a_bad_attempt_body_is_422(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, overrides: dict[str, Any]
) -> None:
    await ready_user(db, api)
    session_id, items = await started(api)

    response = await api.post(
        f"/sessions/{session_id}/attempts", json=attempt(items[0], **overrides)
    )

    assert response.status_code == 422
    assert await attempt_rows(db, session_id) == []


# Complete


async def test_complete_after_every_item_sets_completed_at_and_drops_the_cache(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, today_cache: MemoryTodayCache
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    for item_id in items:
        await api.post(f"/sessions/{session_id}/attempts", json=attempt(item_id))
    await api.get("/sessions/today")
    assert user_id in today_cache.entries

    response = await api.post(f"/sessions/{session_id}/complete")

    assert response.status_code == 200
    assert response.json() == {"session_id": session_id, "status": "completed"}
    row = await session_row(db, session_id)
    assert (row.status, row.completed_at) == ("completed", NOW)
    assert user_id not in today_cache.entries


async def test_complete_with_a_missing_attempt_is_409(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)
    session_id, items = await started(api)
    assert len(items) > 1
    for item_id in items[:-1]:
        await api.post(f"/sessions/{session_id}/attempts", json=attempt(item_id))

    response = await api.post(f"/sessions/{session_id}/complete")

    assert response.status_code == 409
    assert (await session_row(db, session_id)).status == "started"


async def test_complete_before_start_is_409(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)
    session_id, _ = await today(api)

    assert (await api.post(f"/sessions/{session_id}/complete")).status_code == 409


async def test_a_second_complete_returns_completed(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)
    session_id, items = await started(api)
    for item_id in items:
        await api.post(f"/sessions/{session_id}/attempts", json=attempt(item_id))
    await api.post(f"/sessions/{session_id}/complete")

    response = await api.post(f"/sessions/{session_id}/complete")

    assert response.status_code == 200
    assert response.json()["status"] == "completed"


async def test_an_attempt_after_complete_is_409(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)
    session_id, items = await started(api)
    for item_id in items:
        await api.post(f"/sessions/{session_id}/attempts", json=attempt(item_id))
    await api.post(f"/sessions/{session_id}/complete")

    response = await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    assert response.status_code == 409


async def test_complete_of_another_users_session_is_404(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api)
    session_id, _ = await started(api)
    await sign_in(db, api, "Hikaru")

    assert (await api.post(f"/sessions/{session_id}/complete")).status_code == 404


# Today after start


async def test_today_after_start_shows_started_and_a_later_upload_keeps_it(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, _ = await started(api)

    assert (await api.get("/sessions/today")).json()["status"] == "started"

    await age_session(db, UUID(session_id))
    game = await add_game(db, await account_of(db, user_id), "started1")
    assert (await api.post(f"/games/{game}/analysis", json=upload_body([]))).status_code == 201
    body = (await api.get("/sessions/today")).json()

    assert (body["session_id"], body["status"]) == (session_id, "started")


# Concept cards


async def tag_item(db: AsyncConnection, item_id: str, *tags: str) -> None:
    """Gives a puzzle item own-game tags, so it shows their concept cards."""
    await db.execute(
        text("UPDATE items SET themes = :tags WHERE id = :id"), {"tags": list(tags), "id": item_id}
    )


async def cards_of(db: AsyncConnection, user_id: UUID) -> list[tuple[str, UUID | None]]:
    result = await db.execute(
        text(
            "SELECT concept_key, item_id FROM user_concepts WHERE user_id = :id"
            " ORDER BY concept_key"
        ),
        {"id": user_id},
    )
    return [(row.concept_key, row.item_id) for row in result]


async def test_a_solved_attempt_unlocks_the_items_cards(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await tag_item(db, items[0], "center:open", "time:slow-flexible")

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    item = UUID(items[0])
    assert await cards_of(db, user_id) == [("open-center", item), ("save-time-easy", item)]


async def test_a_failed_attempt_unlocks_the_card(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await tag_item(db, items[0], "center:closed")
    body = attempt(items[0], correct=False, hints_used=3)

    await api.post(f"/sessions/{session_id}/attempts", json=body)

    assert await cards_of(db, user_id) == [("closed-center", UUID(items[0]))]


async def test_a_skipped_attempt_unlocks_nothing(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await tag_item(db, items[0], "center:open")
    body = attempt(items[0], correct=False, skipped=True)

    assert (await api.post(f"/sessions/{session_id}/attempts", json=body)).status_code == 201

    assert await cards_of(db, user_id) == []


async def test_a_known_card_keeps_its_first_item(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await tag_item(db, items[0], "center:open")
    await tag_item(db, items[1], "center:open")

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[1]))

    assert await cards_of(db, user_id) == [("open-center", UUID(items[0]))]


async def test_a_repeat_attempt_after_a_skip_unlocks_nothing(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await tag_item(db, items[0], "center:open")
    skip = attempt(items[0], correct=False, skipped=True)
    await api.post(f"/sessions/{session_id}/attempts", json=skip)

    repeat = await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    assert repeat.status_code == 200
    assert await cards_of(db, user_id) == []


async def test_an_item_with_no_cards_writes_no_row(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await tag_item(db, items[0])

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    assert await cards_of(db, user_id) == []


# Find the punishment first (D3)


async def make_own_game(db: AsyncConnection, user_id: UUID, item_id: str) -> None:
    """Turns a puzzle item into an own-game better-move item of the user's game."""
    game = await add_game(db, await account_of(db, user_id), f"own{item_id[-5:]}")
    await db.execute(
        text(
            "UPDATE items SET source = 'user_game', kind = 'better_move', puzzle_id = NULL,"
            " rating = NULL, origin_game_id = :game, origin_ply = 1 WHERE id = :id"
        ),
        {"game": game, "id": item_id},
    )


async def punish_events(db: AsyncConnection, user_id: UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        text(
            "SELECT props FROM events WHERE user_id = :id AND name = 'punish_first'"
            " ORDER BY created_at"
        ),
        {"id": user_id},
    )
    return [row.props for row in result]


async def test_an_own_game_attempt_logs_its_arm(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await make_own_game(db, user_id, items[0])
    body = attempt(items[0], correct=False, refutations=2, punishments_found=1)

    assert (await api.post(f"/sessions/{session_id}/attempts", json=body)).status_code == 201

    arm = punish_arm(user_id, UUID(items[0]))
    assert await punish_events(db, user_id) == [
        punish_props(arm, UUID(session_id), UUID(items[0]), refutations=2, found=1)
    ]


async def test_a_skipped_own_game_attempt_still_logs_its_arm(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await make_own_game(db, user_id, items[0])
    body = attempt(items[0], correct=False, skipped=True, refutations=1)

    await api.post(f"/sessions/{session_id}/attempts", json=body)

    (props,) = await punish_events(db, user_id)
    assert props["refutations"] == 1


async def test_a_repeat_own_game_attempt_logs_nothing_more(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await make_own_game(db, user_id, items[0])
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    assert len(await punish_events(db, user_id)) == 1


async def test_a_puzzle_attempt_logs_no_arm(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0], correct=False))

    assert await punish_events(db, user_id) == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"refutations": 1, "punishments_found": 2},
        {"refutations": -1},
        {"refutations": 51},
    ],
)
async def test_bad_punishment_counts_are_422(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, overrides: dict[str, Any]
) -> None:
    await ready_user(db, api)
    session_id, items = await started(api)
    body = attempt(items[0], correct=False, **overrides)

    assert (await api.post(f"/sessions/{session_id}/attempts", json=body)).status_code == 422


async def test_today_gives_own_game_items_their_arm_and_puzzles_none(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, today_cache: MemoryTodayCache
) -> None:
    user_id = await ready_user(db, api)
    first = (await api.get("/sessions/today")).json()["items"]
    assert {item["punish_arm"] for item in first} == {None}
    await make_own_game(db, user_id, first[0]["item_id"])
    today_cache.entries.clear()

    items = (await api.get("/sessions/today")).json()["items"]

    assert items[0]["punish_arm"] == punish_arm(user_id, UUID(items[0]["item_id"]))
    assert {item["punish_arm"] for item in items[1:]} == {None}


async def test_a_cached_today_still_carries_the_arm(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, today_cache: MemoryTodayCache
) -> None:
    user_id = await ready_user(db, api)
    first = (await api.get("/sessions/today")).json()["items"]
    await make_own_game(db, user_id, first[0]["item_id"])
    today_cache.entries.clear()
    await api.get("/sessions/today")
    assert today_cache.entries[user_id].items[0].punish_arm is None

    cached = (await api.get("/sessions/today")).json()["items"]

    assert cached[0]["punish_arm"] == punish_arm(user_id, UUID(first[0]["item_id"]))


# Human-optimal hint (G12)


async def hint_events(db: AsyncConnection, user_id: UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        text("SELECT props FROM events WHERE user_id = :id AND name = 'human_hint'"),
        {"id": user_id},
    )
    return [row.props for row in result]


async def test_an_own_game_attempt_with_a_hint_source_logs_the_server_arm(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await make_own_game(db, user_id, items[0])
    sent = {"source": "engine", "fallback": "off"}
    body = attempt(items[0], correct=False, hints_used=1, human_hint=sent)

    assert (await api.post(f"/sessions/{session_id}/attempts", json=body)).status_code == 201

    arm = hint_arm(user_id, UUID(items[0]))
    expected = hint_props(arm, UUID(session_id), AttemptBody.model_validate(body))
    assert await hint_events(db, user_id) == [expected]


async def test_no_hint_source_or_a_puzzle_logs_no_hint_event(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await make_own_game(db, user_id, items[0])
    sent = {"source": None, "fallback": None}

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[1], human_hint=sent))

    assert await hint_events(db, user_id) == []


async def test_today_gives_own_game_items_their_hint_arm_and_the_human_arm_a_rating(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, today_cache: MemoryTodayCache
) -> None:
    user_id = await ready_user(db, api)
    first = (await api.get("/sessions/today")).json()["items"]
    await make_own_game(db, user_id, first[0]["item_id"])
    today_cache.entries.clear()

    items = (await api.get("/sessions/today")).json()["items"]

    arm = hint_arm(user_id, UUID(items[0]["item_id"]))
    assert items[0]["hint_arm"] == arm
    assert isinstance(items[0]["hint_elo"], int) == (arm == "human")
    assert {(item["hint_arm"], item["hint_elo"]) for item in items[1:]} == {(None, None)}


# Play it out (row G16)


async def play_events(db: AsyncConnection, user_id: UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        text("SELECT props FROM events WHERE user_id = :id AND name = 'play_it_out'"),
        {"id": user_id},
    )
    return [row.props for row in result]


async def test_a_play_it_out_report_logs_the_server_arm_on_own_game_items_only(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await make_own_game(db, user_id, items[0])
    sent = {"outcome": "done", "moves": 8, "start_win": 52, "end_win": 41, "best_win": 63}

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0], play_it_out=sent))
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[1], play_it_out=sent))

    arm = play_arm(user_id, UUID(items[0]))
    expected = play_props(arm, UUID(session_id), UUID(items[0]), PlayItOutSent.model_validate(sent))
    assert await play_events(db, user_id) == [expected]


async def test_today_gives_the_slide_item_its_play_arm_and_a_rating(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, today_cache: MemoryTodayCache
) -> None:
    user_id = await ready_user(db, api)
    body = (await api.get("/sessions/today")).json()
    slide = body["items"][0]["item_id"]
    await make_own_game(db, user_id, slide)
    await db.execute(
        text(
            "INSERT INTO events (user_id, name, props) SELECT :user, 'slide_item',"
            " jsonb_build_object('day', CAST(:day AS text), 'shown', true, 'game_id', origin_game_id::text,"
            " 'ply', origin_ply) FROM items WHERE id = :id"
        ),
        {"user": user_id, "day": body["day"], "id": slide},
    )
    today_cache.entries.clear()

    items = (await api.get("/sessions/today")).json()["items"]

    assert items[0]["play_out"]["arm"] == play_arm(user_id, UUID(slide))
    assert isinstance(items[0]["play_out"]["elo"], int)
    assert {item["play_out"] is None for item in items[1:]} == {True}


# Ghost of your past move (D11)


async def add_game_move(db: AsyncConnection, item_id: str, move_uci: str) -> None:
    """Stores the game move at the item's origin ply."""
    await db.execute(
        text(
            "INSERT INTO move_analysis (game_id, ply, epd, move_uci, best_move_uci, eval_cp,"
            " classification, lines)"
            " SELECT origin_game_id, origin_ply, epd, :move, solution_uci[1], 0, 'mistake',"
            " '[]'::jsonb FROM items WHERE id = :id"
        ),
        {"move": move_uci, "id": item_id},
    )


async def other_move(db: AsyncConnection, item_id: str) -> str:
    """A move unlike the item's answer. The format check is all the row needs."""
    answer = (
        await db.execute(text("SELECT solution_uci[1] FROM items WHERE id = :id"), {"id": item_id})
    ).scalar_one()
    return "a1a2" if answer != "a1a2" else "a2a3"


async def ghost_events(db: AsyncConnection, user_id: UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        text(
            "SELECT props FROM events WHERE user_id = :id AND name = 'ghost_move'"
            " ORDER BY created_at"
        ),
        {"id": user_id},
    )
    return [row.props for row in result]


async def test_a_correct_attempt_with_a_game_move_logs_its_ghost_arm(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await make_own_game(db, user_id, items[0])
    await add_game_move(db, items[0], await other_move(db, items[0]))

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    arm = ghost_arm(user_id, UUID(items[0]))
    assert await ghost_events(db, user_id) == [ghost_props(arm, UUID(session_id), UUID(items[0]))]


async def test_a_wrong_attempt_logs_no_ghost_arm(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await make_own_game(db, user_id, items[0])
    await add_game_move(db, items[0], await other_move(db, items[0]))

    await api.post(
        f"/sessions/{session_id}/attempts", json=attempt(items[0], correct=False, refutations=1)
    )

    assert await ghost_events(db, user_id) == []


async def test_a_game_move_equal_to_the_answer_logs_no_ghost_arm(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await make_own_game(db, user_id, items[0])
    answer = (
        await db.execute(text("SELECT solution_uci[1] FROM items WHERE id = :id"), {"id": items[0]})
    ).scalar_one()
    await add_game_move(db, items[0], answer)

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    assert await ghost_events(db, user_id) == []


async def test_today_sends_the_game_move_in_the_ghost_arm_only(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, today_cache: MemoryTodayCache
) -> None:
    user_id = await ready_user(db, api)
    first = (await api.get("/sessions/today")).json()["items"]
    assert all(item["ghost"] is None for item in first)
    item_id = first[0]["item_id"]
    await make_own_game(db, user_id, item_id)
    move = await other_move(db, item_id)
    await add_game_move(db, item_id, move)
    today_cache.entries.clear()

    items = (await api.get("/sessions/today")).json()["items"]

    stored = today_cache.entries[user_id].items[0].ghost
    assert stored is not None and stored.uci == move
    if ghost_arm(user_id, UUID(item_id)) == "ghost":
        assert items[0]["ghost"]["uci"] == move
        assert items[0]["ghost"]["played_at"].startswith("2026-11-22")
    else:
        assert items[0]["ghost"] is None
    assert all(item["ghost"] is None for item in items[1:])


# Graded scoring (c9 PR A)


def graded(app: FastAPI, flag: bool) -> None:
    settings = make_test_settings().model_copy(update={"graded_scoring_enabled": flag})
    app.dependency_overrides[get_settings] = lambda: settings


async def scores(db: AsyncConnection, session_id: str) -> list[float | None]:
    result = await db.execute(
        text("SELECT score FROM attempts WHERE session_id = :id ORDER BY created_at"),
        {"id": session_id},
    )
    return [row.score for row in result]


async def test_the_flag_stores_the_score_of_an_own_game_solve(
    app: FastAPI, db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    graded(app, True)
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await make_own_game(db, user_id, items[0])

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0], score=0.5))
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[1], score=0.5))

    # The second item is a puzzle. Puzzles keep exact answers.
    assert await scores(db, session_id) == [pytest.approx(0.5), None]


async def test_the_flag_off_ignores_the_score(
    app: FastAPI, db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    graded(app, False)
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await make_own_game(db, user_id, items[0])

    response = await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0], score=0.5))

    assert response.status_code == 201
    assert await scores(db, session_id) == [None]
