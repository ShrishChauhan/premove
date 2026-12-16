"""Item Elo store (row G8): which attempts move the ratings, by how much, and the event."""

from datetime import date
from typing import Any
from uuid import UUID

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection
from test_schema_training import insert_attempt, insert_item, insert_session, insert_user
from test_session_progress import attempt, make_own_game, started
from test_sessions_today import NOW, ready_user

from premove.sessions.item_rating import is_rated, item_prior, rate_attempt
from premove.sessions.router import utc_now
from premove.sessions.success_target import success_target
from premove_chess.item_elo import K_ITEM, K_USER

pytestmark = pytest.mark.anyio


@pytest.fixture
def at_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


async def ratings(db: AsyncConnection, user_id: UUID, item_id: UUID | str) -> Any:
    result = await db.execute(
        text(
            "SELECT u.elo_offset, u.elo_attempts, i.elo, i.elo_attempts AS item_attempts"
            " FROM users u, items i WHERE u.id = :user_id AND i.id = :item_id"
        ),
        {"user_id": user_id, "item_id": item_id},
    )
    return result.one()


async def first_try(db: AsyncConnection) -> tuple[UUID, UUID]:
    """A user with no games and one attempt at a puzzle rated 1500."""
    user_id = await insert_user(db)
    item_id = await insert_item(db)
    session_id = await insert_session(db, user_id, item_ids=[item_id])
    await insert_attempt(db, user_id, session_id, item_id)
    return user_id, item_id


# Pure rules


def test_puzzles_have_their_rating_as_prior_and_own_game_items_none() -> None:
    assert item_prior(1640) == 1640.0
    assert item_prior(None) is None


@pytest.mark.parametrize(
    ("skipped", "worked", "rated"),
    [(False, None, True), (False, "known", True), (True, None, False), (True, "watched", False)],
)
def test_skips_and_watched_examples_are_not_rated(skipped: bool, worked: Any, rated: bool) -> None:
    assert is_rated(skipped, worked) is rated


# The store


async def test_a_solve_raises_the_user_and_lowers_the_item(db: AsyncConnection) -> None:
    user_id, item_id = await first_try(db)

    # Equal ratings predict an even chance before the update.
    assert await rate_attempt(db, user_id, item_id, solved=True) == pytest.approx(0.5)

    row = await ratings(db, user_id, item_id)
    assert row.elo_offset == pytest.approx(K_USER / 2)
    assert row.elo == pytest.approx(1500 - K_ITEM / 2)
    assert (row.elo_attempts, row.item_attempts) == (1, 1)


async def test_a_miss_lowers_the_user_and_raises_the_item(db: AsyncConnection) -> None:
    user_id, item_id = await first_try(db)

    await rate_attempt(db, user_id, item_id, solved=False)

    row = await ratings(db, user_id, item_id)
    assert row.elo_offset == pytest.approx(-K_USER / 2)
    assert row.elo == pytest.approx(1500 + K_ITEM / 2)


async def test_a_second_attempt_at_the_item_moves_nothing(db: AsyncConnection) -> None:
    user_id, item_id = await first_try(db)
    later = await insert_session(db, user_id, item_ids=[item_id], scheduled_for=date(2026, 10, 20))
    await insert_attempt(db, user_id, later, item_id)

    assert await rate_attempt(db, user_id, item_id, solved=True) is None

    row = await ratings(db, user_id, item_id)
    assert (row.elo_offset, row.elo, row.elo_attempts) == (0, None, 0)


async def test_the_next_user_starts_from_the_moved_item(db: AsyncConnection) -> None:
    first, item_id = await first_try(db)
    await rate_attempt(db, first, item_id, solved=True)
    second = await insert_user(db)
    session_id = await insert_session(db, second, item_ids=[item_id])
    await insert_attempt(db, second, session_id, item_id)

    await rate_attempt(db, second, item_id, solved=True)

    row = await ratings(db, second, item_id)
    # The first solve made the item easier, so the second solve surprises less.
    assert row.item_attempts == 2
    assert row.elo < 1500 - K_ITEM / 2
    assert 0 < row.elo_offset < K_USER / 2


async def test_an_item_elo_needs_a_rated_attempt(db: AsyncConnection) -> None:
    item_id = await insert_item(db)

    with pytest.raises(IntegrityError):
        await db.execute(text("UPDATE items SET elo_attempts = 1 WHERE id = :id"), {"id": item_id})


# The attempts route


async def test_a_puzzle_solve_with_no_hint_moves_the_ratings(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    row = await ratings(db, user_id, items[0])
    assert (row.elo_attempts, row.item_attempts) == (1, 1)
    assert row.elo_offset > 0


async def test_a_hinted_try_counts_as_a_miss(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    body = attempt(items[0], correct=False, hints_used=1)

    assert (await api.post(f"/sessions/{session_id}/attempts", json=body)).status_code == 201
    assert (await ratings(db, user_id, items[0])).elo_offset < 0


async def test_a_skip_moves_nothing(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    body = attempt(items[0], correct=False, skipped=True)

    await api.post(f"/sessions/{session_id}/attempts", json=body)

    row = await ratings(db, user_id, items[0])
    assert (row.elo_attempts, row.elo) == (0, None)


async def test_an_own_game_item_moves_nothing(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    await make_own_game(db, user_id, items[0])

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    row = await ratings(db, user_id, items[0])
    assert (row.elo_attempts, row.elo) == (0, None)


async def success_events(db: AsyncConnection, user_id: UUID) -> list[Any]:
    result = await db.execute(
        text("SELECT props FROM events WHERE user_id = :id AND name = 'success_target'"),
        {"id": user_id},
    )
    return list(result.scalars())


async def test_a_rated_daily_try_logs_the_arm_and_the_chance(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)

    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))
    await api.post(f"/sessions/{session_id}/attempts", json=attempt(items[0]))

    (props,) = await success_events(db, user_id)
    assert props["arm"] == round(100 * success_target(user_id))
    assert (props["session_id"], props["item_id"]) == (str(session_id), str(items[0]))
    assert props["solved"] is True
    assert 0 < props["chance"] < 1


async def test_a_skip_logs_no_success_target(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id, items = await started(api)
    body = attempt(items[0], correct=False, skipped=True)

    await api.post(f"/sessions/{session_id}/attempts", json=body)

    assert await success_events(db, user_id) == []
