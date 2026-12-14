"""The weekly knight journey (design row D4): the pure week rules, then `GET /sessions/week`."""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import sign_in
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_session_store import insert_attempt, insert_puzzle_item, insert_session
from test_sessions_today import set_up

from premove.sessions.returns import MOVE_STEP
from premove.sessions.router import utc_now
from premove.sessions.schemas import WeekRhythm
from premove.sessions.week import week_rhythm

pytestmark = pytest.mark.anyio

# Tuesday Nov 24, 20:00 UTC. The week started on Monday Nov 23.
NOW = datetime(2026, 11, 24, 20, tzinfo=UTC)
MONDAY = date(2026, 11, 23)


def at(day: date, hour: int = 12) -> datetime:
    """An instant on `day` in UTC."""
    return datetime(day.year, day.month, day.day, hour, tzinfo=UTC)


def week(
    completed: list[datetime],
    *,
    target: int = 3,
    zone: str = "UTC",
    solved: tuple[datetime, ...] = (),
) -> WeekRhythm:
    return week_rhythm(completed, zone, NOW, target, solved=solved)


# The pure week rules


def test_no_sessions_start_on_a1() -> None:
    assert week([]) == WeekRhythm(
        week_start=MONDAY, hops=0, target=3, weeks_kept=0, fresh_start=False, solved=0
    )


def test_the_week_starts_on_monday() -> None:
    sunday = MONDAY - timedelta(days=1)

    result = week([at(sunday), at(MONDAY), at(MONDAY + timedelta(days=1), hour=8)])

    assert (result.week_start, result.hops) == (MONDAY, 2)


def test_the_week_follows_the_users_timezone() -> None:
    # Sunday 20:00 UTC is Monday 01:30 in Kolkata, so the session opens the new week there.
    late_sunday = at(MONDAY - timedelta(days=1), hour=20)

    assert week([late_sunday], zone="Asia/Kolkata").hops == 1
    assert week([late_sunday], zone="UTC").hops == 0


def test_each_session_is_one_hop_even_on_one_day() -> None:
    assert week([at(MONDAY, 8), at(MONDAY, 9), at(MONDAY, 10)]).hops == 3


def test_a_missed_day_costs_nothing() -> None:
    # Monday trained, Tuesday missed so far. The Monday hop stays.
    assert week([at(MONDAY)]).hops == 1


def test_weeks_kept_counts_every_kept_week_and_never_resets() -> None:
    kept = [at(MONDAY - timedelta(weeks=3, days=-i)) for i in range(3)]
    short = [at(MONDAY - timedelta(weeks=2))]
    kept_again = [at(MONDAY - timedelta(weeks=1, days=-i)) for i in range(4)]

    result = week(kept + short + kept_again)

    assert result.weeks_kept == 2


def test_this_week_counts_once_it_reaches_the_target() -> None:
    assert week([at(MONDAY, hour) for hour in (8, 9)]).weeks_kept == 0
    assert week([at(MONDAY, hour) for hour in (8, 9, 10)]).weeks_kept == 1


def test_a_short_week_opens_with_a_fresh_start() -> None:
    last_week = [at(MONDAY - timedelta(days=5))]

    assert week(last_week).fresh_start is True


def test_an_empty_last_week_after_training_is_short() -> None:
    assert week([at(MONDAY - timedelta(weeks=2))]).fresh_start is True


def test_a_kept_week_gives_no_fresh_start() -> None:
    last_week = [at(MONDAY - timedelta(days=d)) for d in (1, 2, 3)]

    assert week(last_week).fresh_start is False


def test_the_first_hop_hides_the_fresh_start() -> None:
    assert week([at(MONDAY - timedelta(days=5)), at(MONDAY)]).fresh_start is False


def test_a_new_user_gets_no_fresh_start() -> None:
    assert week([]).fresh_start is False


def test_a_session_after_now_counts_in_no_week() -> None:
    assert week([at(MONDAY + timedelta(weeks=1))]) == week([])


def test_solved_counts_this_weeks_solves_only() -> None:
    solves = (at(MONDAY - timedelta(days=1)), at(MONDAY), at(MONDAY + timedelta(days=1), 8))

    assert week([], solved=solves).solved == 2


def test_solved_follows_the_users_timezone() -> None:
    # Sunday 20:00 UTC is Monday 01:30 in Kolkata, so the solve counts in the new week there.
    late_sunday = (at(MONDAY - timedelta(days=1), hour=20),)

    assert week([], zone="Asia/Kolkata", solved=late_sunday).solved == 1
    assert week([], zone="UTC", solved=late_sunday).solved == 0


def test_a_week_with_no_solves_counts_none() -> None:
    assert week([at(MONDAY)], solved=(at(MONDAY - timedelta(weeks=1)),)).solved == 0


# GET /sessions/week, real database


@pytest.fixture
def at_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


async def add_session(
    db: AsyncConnection, user_id: UUID, completed_at: datetime | None, day: date
) -> None:
    """One session row. `completed_at` None leaves it scheduled."""
    await db.execute(
        text(
            "INSERT INTO sessions (user_id, scheduled_for, status, item_ids, item_roles,"
            " completed_at) VALUES (:user_id, :day, :status, ARRAY[CAST(:item AS uuid)],"
            " ARRAY['core'], :completed_at)"
        ),
        {
            "user_id": user_id,
            "day": day,
            "status": "scheduled" if completed_at is None else "completed",
            "item": str(uuid4()),
            "completed_at": completed_at,
        },
    )


async def test_week_needs_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.get("/sessions/week")).status_code == 401


async def test_week_needs_setup(db: AsyncConnection, api: httpx.AsyncClient, at_now: None) -> None:
    await sign_in(db, api)

    response = await api.get("/sessions/week")

    assert (response.status_code, response.json()) == (409, {"detail": "Setup not done"})


async def test_week_counts_own_completed_sessions(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    other = await sign_in(db, api, username="Hikaru")
    await add_session(db, other, at(MONDAY), MONDAY)
    user_id = await sign_in(db, api)
    await set_up(db, user_id)
    await add_session(db, user_id, at(MONDAY - timedelta(days=4)), MONDAY - timedelta(days=4))
    await add_session(db, user_id, at(MONDAY), MONDAY)
    await add_session(db, user_id, None, MONDAY + timedelta(days=1))

    response = await api.get("/sessions/week")

    assert response.status_code == 200
    assert response.json() == {
        "week_start": MONDAY.isoformat(),
        "hops": 1,
        "target": 4,
        "weeks_kept": 0,
        "fresh_start": False,
        "solved": 0,
    }


async def test_week_counts_own_solves_without_the_move_step(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    other = await sign_in(db, api, username="Hikaru")
    user_id = await sign_in(db, api)
    await set_up(db, user_id)
    items = [await insert_puzzle_item(db, f"w{n}") for n in range(5)]
    mine = await insert_session(db, user_id, MONDAY, items)
    theirs = await insert_session(db, other, MONDAY, items[:1])
    await insert_attempt(db, other, theirs, items[0], correct=True, created_at=at(MONDAY))
    await insert_attempt(db, user_id, mine, items[0], correct=True, created_at=at(MONDAY))
    await insert_attempt(db, user_id, mine, items[1], correct=False, created_at=at(MONDAY))
    await insert_attempt(
        db, user_id, mine, items[2], correct=True, created_at=at(MONDAY), hints_used=MOVE_STEP
    )
    await insert_attempt(
        db, user_id, mine, items[3], correct=True, created_at=at(MONDAY), hints_used=2
    )
    last_week = at(MONDAY - timedelta(days=2))
    await insert_attempt(db, user_id, mine, items[4], correct=True, created_at=last_week)

    response = await api.get("/sessions/week")

    assert response.json()["solved"] == 2
