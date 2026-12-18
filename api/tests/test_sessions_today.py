import asyncio
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

import httpx
import pytest
from conftest import MemoryTodayCache, sign_in
from fastapi import FastAPI
from session_builders import puzzle_pool
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool
from test_games import account_of, add_game, upload_body
from test_session_store import (
    cp,
    insert_attempt,
    insert_focus,
    insert_game,
    insert_move,
    insert_puzzle_item,
    insert_puzzles,
    insert_session,
)

from premove.db.engine import asyncpg_url
from premove.db.models import TrainingSession as Session
from premove.sessions import local_day, session_seed, today_session
from premove.sessions.play_it_out import play_arm
from premove.sessions.router import utc_now
from premove.sessions.schemas import PlayOut
from premove.sessions.slide_items import slide_arm
from premove.sessions.slide_mix import mix_arm
from premove.sessions.today import _read_statement

pytestmark = pytest.mark.anyio

# 20:00 UTC on Nov 24 is Nov 25 in Kolkata and Nov 24 in New York.
NOW = datetime(2026, 11, 24, 20, tzinfo=UTC)
DAY = date(2026, 11, 24)
KOLKATA_DAY = date(2026, 11, 25)


# Pure helpers


def test_local_day_uses_the_timezone() -> None:
    assert local_day("Asia/Kolkata", NOW) == KOLKATA_DAY
    assert local_day("America/New_York", NOW) == DAY
    assert local_day("UTC", NOW) == DAY


def test_seed_is_stable_and_differs_by_day_and_user() -> None:
    user = UUID(int=1)

    seed = session_seed(user, DAY)

    assert seed == session_seed(UUID(int=1), date(2026, 11, 24))
    assert seed != session_seed(user, DAY + timedelta(days=1))
    assert seed != session_seed(UUID(int=2), DAY)
    assert 0 <= seed < 2**64


# Builders


async def set_up(
    db: AsyncConnection, user_id: UUID, *, minutes: int = 10, timezone: str = "UTC"
) -> None:
    """Training settings and a timezone, as the setup screen saves them."""
    await db.execute(
        text(
            "INSERT INTO training_settings (user_id, cue_time, session_minutes, weekly_target)"
            " VALUES (:user_id, '08:00', :minutes, 4)"
        ),
        {"user_id": user_id, "minutes": minutes},
    )
    await db.execute(
        text("UPDATE users SET timezone = :tz WHERE id = :user_id"),
        {"tz": timezone, "user_id": user_id},
    )


async def add_puzzles(db: AsyncConnection, prefix: str = "t") -> None:
    """Twenty puzzles with different positions, enough for a full session."""
    pool = puzzle_pool([700 + 60 * i for i in range(20)])
    await insert_puzzles(db, [replace(p, puzzle_id=f"{prefix}{p.puzzle_id}") for p in pool])


async def session_rows(db: AsyncConnection, user_id: UUID) -> list[Any]:
    result = await db.execute(
        text("SELECT id, scheduled_for FROM sessions WHERE user_id = :user_id"),
        {"user_id": user_id},
    )
    return list(result)


async def age_session(db: AsyncConnection, session_id: UUID, hours: int = 1) -> None:
    """Moves the build time back, so a later analysis counts as new."""
    await db.execute(
        text("UPDATE sessions SET created_at = now() - make_interval(hours => :h) WHERE id = :id"),
        {"h": hours, "id": session_id},
    )


@pytest.fixture
def at_now(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


async def ready_user(db: AsyncConnection, api: httpx.AsyncClient, **settings: Any) -> UUID:
    user_id = await sign_in(db, api)
    await set_up(db, user_id, **settings)
    await add_puzzles(db)
    return user_id


# The route


async def test_today_needs_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.get("/sessions/today")).status_code == 401


async def test_today_needs_setup(db: AsyncConnection, api: httpx.AsyncClient, at_now: None) -> None:
    await sign_in(db, api)

    response = await api.get("/sessions/today")

    assert response.status_code == 409
    assert response.json() == {"detail": "Setup not done"}


async def test_first_open_builds_and_saves_the_session(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)

    response = await api.get("/sessions/today")

    assert response.status_code == 200
    body = response.json()
    assert body["day"] == DAY.isoformat()
    assert body["status"] == "scheduled"
    rows = await session_rows(db, user_id)
    assert [(str(r.id), r.scheduled_for) for r in rows] == [(body["session_id"], DAY)]
    roles = [item["role"] for item in body["items"]]
    assert roles[0] == "warm_up"
    assert roles[-1] == "close"
    stored = await db.execute(
        text("SELECT item_ids, item_roles FROM sessions WHERE id = :id"),
        {"id": body["session_id"]},
    )
    item_ids, item_roles = stored.one()
    assert [item["item_id"] for item in body["items"]] == [str(i) for i in item_ids]
    assert roles == item_roles
    first = body["items"][0]
    assert first["source"] == "lichess_puzzle"
    assert first["kind"] == "puzzle"
    assert isinstance(first["rating"], int)
    assert first["solution_uci"]


async def test_second_open_returns_the_same_session(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)

    first = (await api.get("/sessions/today")).json()
    second = (await api.get("/sessions/today")).json()

    assert second == first
    assert len(await session_rows(db, user_id)) == 1


async def test_session_length_follows_training_settings(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    await ready_user(db, api, minutes=5)
    short = (await api.get("/sessions/today")).json()["items"]
    other = await sign_in(db, api, "Hikaru")
    await set_up(db, other, minutes=10)
    long = (await api.get("/sessions/today")).json()["items"]

    def core(items: list[dict[str, Any]]) -> int:
        return sum(item["role"] == "core" for item in items)

    assert core(short) < core(long)


async def test_the_local_day_decides_the_row(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api, timezone="Asia/Kolkata")

    body = (await api.get("/sessions/today")).json()

    assert body["day"] == KOLKATA_DAY.isoformat()
    assert [r.scheduled_for for r in await session_rows(db, user_id)] == [KOLKATA_DAY]


async def test_empty_inputs_give_an_empty_session(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await sign_in(db, api)
    await set_up(db, user_id)

    response = await api.get("/sessions/today")

    assert response.status_code == 200
    assert response.json() == {
        "day": DAY.isoformat(),
        "session_id": None,
        "status": "empty",
        "items": [],
        "left_off": None,
        "how_sure": None,
    }
    assert await session_rows(db, user_id) == []


async def test_a_saved_row_wins_over_a_new_build(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    item_id = await insert_puzzle_item(db, "saved", rating=1500)
    session_id = await insert_session(db, user_id, DAY, [item_id])
    # A game analyzed before the build does not make the row stale.
    await insert_game(db, await account_of(db, user_id), NOW - timedelta(days=2), rating=1500)

    body = (await api.get("/sessions/today")).json()

    assert body["session_id"] == str(session_id)
    assert [item["item_id"] for item in body["items"]] == [str(item_id)]
    assert body["items"][0]["role"] == "core"


# Stale sessions


async def test_an_upload_after_the_build_gives_a_new_session(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    game = await add_game(db, await account_of(db, user_id), "stale001")
    first = (await api.get("/sessions/today")).json()["session_id"]
    await age_session(db, first)

    upload = await api.post(f"/games/{game}/analysis", json=upload_body([]))

    assert upload.status_code == 201
    # The upload itself leaves the row alone.
    assert [str(r.id) for r in await session_rows(db, user_id)] == [first]
    second = (await api.get("/sessions/today")).json()["session_id"]
    assert second != first
    assert [str(r.id) for r in await session_rows(db, user_id)] == [second]


async def test_a_repeat_upload_keeps_the_session(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    game = await add_game(db, await account_of(db, user_id), "stale002")
    await api.post(f"/games/{game}/analysis", json=upload_body([]))
    await db.execute(text("UPDATE games SET analyzed_at = now() - interval '2 hours'"))
    first = (await api.get("/sessions/today")).json()["session_id"]
    await age_session(db, first)

    repeat = await api.post(f"/games/{game}/analysis", json=upload_body([]))

    assert repeat.status_code == 200
    assert (await api.get("/sessions/today")).json()["session_id"] == first


async def test_a_stale_session_with_an_attempt_stays(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    body = (await api.get("/sessions/today")).json()
    session_id = UUID(body["session_id"])
    item_id = UUID(body["items"][0]["item_id"])
    await insert_attempt(db, user_id, session_id, item_id, correct=True, created_at=NOW)
    await age_session(db, session_id)
    await insert_game(db, await account_of(db, user_id), NOW - timedelta(minutes=5))
    await db.execute(text("UPDATE games SET analyzed_at = now()"))

    assert (await api.get("/sessions/today")).json()["session_id"] == str(session_id)


async def test_a_started_session_stays(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None, today_cache: MemoryTodayCache
) -> None:
    user_id = await ready_user(db, api)
    session_id = (await api.get("/sessions/today")).json()["session_id"]
    await db.execute(
        text("UPDATE sessions SET status = 'started' WHERE id = :id"), {"id": session_id}
    )
    # D5 drops the cached entry when a session starts.
    await today_cache.drop(user_id)
    await age_session(db, UUID(session_id))
    await insert_game(db, await account_of(db, user_id), NOW - timedelta(minutes=5))
    await db.execute(text("UPDATE games SET analyzed_at = now()"))

    body = (await api.get("/sessions/today")).json()

    assert (body["session_id"], body["status"]) == (session_id, "started")


async def test_another_users_upload_keeps_the_session(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    session_id = (await api.get("/sessions/today")).json()["session_id"]
    await age_session(db, UUID(session_id))
    other = await sign_in(db, api, "Hikaru")
    await insert_game(db, await account_of(db, other), NOW - timedelta(minutes=5))
    await db.execute(text("UPDATE games SET analyzed_at = now()"))

    body = await today_session(db, user_id, NOW)

    assert str(body.session_id) == session_id


async def test_a_focus_agreed_after_the_build_gives_a_new_session(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await ready_user(db, api)
    first = (await today_session(db, user_id, NOW)).session_id
    assert first is not None
    await age_session(db, first)

    await insert_focus(db, user_id, "conversion", DAY, datetime.now(UTC))

    second = (await today_session(db, user_id, NOW)).session_id
    assert second not in (None, first)
    assert [r.id for r in await session_rows(db, user_id)] == [second]


async def test_a_focus_agreed_before_the_build_keeps_the_session(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await ready_user(db, api)
    # Built after the focus: `created_at` is the wall clock, later than `NOW`.
    await insert_focus(db, user_id, "conversion", DAY, NOW - timedelta(days=1))
    first = (await today_session(db, user_id, NOW)).session_id

    assert (await today_session(db, user_id, NOW)).session_id == first


async def test_a_focus_keeps_a_started_session(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await ready_user(db, api)
    first = (await today_session(db, user_id, NOW)).session_id
    assert first is not None
    await db.execute(text("UPDATE sessions SET status = 'started' WHERE id = :id"), {"id": first})
    await age_session(db, first)

    await insert_focus(db, user_id, "conversion", DAY, datetime.now(UTC))

    body = await today_session(db, user_id, NOW)
    assert (body.session_id, body.status) == (first, "started")


async def test_another_users_focus_keeps_the_session(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await ready_user(db, api)
    first = (await today_session(db, user_id, NOW)).session_id
    assert first is not None
    await age_session(db, first)
    other = await sign_in(db, api, "Hikaru")

    await insert_focus(db, other, "conversion", DAY, datetime.now(UTC))

    assert (await today_session(db, user_id, NOW)).session_id == first


async def test_stale_read_uses_the_analyzed_and_focus_indexes(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await ready_user(db, api)
    account_id = await account_of(db, user_id)
    for days in range(1, 6):
        await insert_game(db, account_id, NOW - timedelta(days=days))
    await insert_session(db, user_id, DAY, [await insert_puzzle_item(db, "idx", rating=1500)])
    # The test table is tiny, so the planner would pick a seq scan without this.
    await db.execute(text("SET LOCAL enable_seqscan = off"))
    compiled = _read_statement(Session.user_id == user_id, Session.scheduled_for == DAY).compile()

    plan = await db.execute(text(f"EXPLAIN {compiled}"), compiled.params)

    lines = "\n".join(line for (line,) in plan)
    assert "ix_games_analyzed" in lines
    assert "ix_user_focus_user_agreed" in lines


# Parallel opens. These commit, so they clean up in `finally`.


@pytest.fixture
async def engine(migrated_db: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(asyncpg_url(migrated_db), poolclass=NullPool)
    try:
        yield engine
    finally:
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM users WHERE display_name = 'parallel'"))
            await conn.execute(text("DELETE FROM items WHERE puzzle_id LIKE 'par%'"))
            await conn.execute(text("DELETE FROM lichess_puzzles WHERE puzzle_id LIKE 'par%'"))
        await engine.dispose()


async def committed_user(engine: AsyncEngine, *, stale: bool) -> UUID:
    async with engine.begin() as conn:
        user_id: UUID = (
            await conn.execute(
                text("INSERT INTO users (display_name) VALUES ('parallel') RETURNING id")
            )
        ).scalar_one()
        await set_up(conn, user_id)
        await add_puzzles(conn, "par")
        if stale:
            account_id: UUID = (
                await conn.execute(
                    text(
                        "INSERT INTO linked_accounts (user_id, provider, provider_user_id,"
                        " username) VALUES (:id, 'lichess', 'parallel', 'parallel') RETURNING id"
                    ),
                    {"id": user_id},
                )
            ).scalar_one()
            await insert_game(conn, account_id, datetime.now(UTC) - timedelta(minutes=30))
            old = await insert_session(
                conn, user_id, DAY, [await insert_puzzle_item(conn, "parold")]
            )
            await age_session(conn, old)
    return user_id


async def open_in_parallel(engine: AsyncEngine, user_id: UUID) -> tuple[UUID | None, UUID | None]:
    """A builds and holds its transaction. B opens meanwhile, then A commits."""
    async with engine.connect() as a, engine.connect() as b:
        await a.begin()
        first = await today_session(a, user_id, NOW)
        await b.begin()
        second_task = asyncio.create_task(today_session(b, user_id, NOW))
        await asyncio.sleep(0.5)
        assert not second_task.done(), "B should wait on A's rows"
        await a.commit()
        second = await second_task
        await b.commit()
    return first.session_id, second.session_id


@pytest.mark.parametrize("stale", [False, True], ids=["fresh", "stale"])
async def test_parallel_opens_return_one_session(engine: AsyncEngine, stale: bool) -> None:
    user_id = await committed_user(engine, stale=stale)

    first, second = await open_in_parallel(engine, user_id)

    assert first is not None
    assert second == first
    async with engine.connect() as conn:
        ids = (
            await conn.execute(text("SELECT id FROM sessions WHERE user_id = :id"), {"id": user_id})
        ).scalars()
        assert list(ids) == [first]


async def test_items_carry_their_concept_cards(
    db: AsyncConnection, api: httpx.AsyncClient, at_now: None
) -> None:
    user_id = await ready_user(db, api)
    built = await today_session(db, user_id, NOW)
    tagged = built.items[0].item_id
    await db.execute(
        text("UPDATE items SET themes = ARRAY['center:open', 'fork'] WHERE id = :id"),
        {"id": tagged},
    )

    session = await today_session(db, user_id, NOW)

    # The Lichess label `fork` alone gives no card. The detector finds none in the line.
    assert session.items[0].concepts == ["open-center"]
    # The close item may review the tagged item, so it shares the row.
    assert all(item.concepts == [] for item in session.items if item.item_id != tagged)


# Slide items (c8 PR 4, arm G14)

SLIDE_START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -"
SLIDE_EVALS = ((0, -30), (-30, -60), (-60, -150), (-150, -180), (-180, -200), (-200, -220))


async def add_slide_game(db: AsyncConnection, user_id: UUID) -> UUID:
    """One analyzed White game with a slow slide. Its worst own move is ply 5."""
    game_id = await insert_game(db, await account_of(db, user_id), NOW - timedelta(days=2))
    evals = (*SLIDE_EVALS, (-220, -230), (-230, -240))
    for index, (before, after) in enumerate(evals):
        await insert_move(
            db,
            game_id,
            1 + 2 * index,
            epd=SLIDE_START,
            move="a2a3",
            best="e2e4",
            before=cp(before),
            after=cp(after),
            classification="good",
        )
    return game_id


async def slide_events(db: AsyncConnection, user_id: UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        text("SELECT props FROM events WHERE user_id = :u AND name = 'slide_item'"),
        {"u": user_id},
    )
    return [row.props for row in result]


@pytest.mark.parametrize("flag", [True, False])
async def test_a_slide_game_logs_the_arm_and_shows_only_in_the_slide_arm(
    db: AsyncConnection, api: httpx.AsyncClient, flag: bool
) -> None:
    user_id = await ready_user(db, api)
    game_id = await add_slide_game(db, user_id)

    body = await today_session(db, user_id, NOW, flag)

    arm = slide_arm(user_id)
    shown = flag and arm == "slide"
    origins = await db.execute(
        text("SELECT origin_game_id, origin_ply FROM items WHERE id = ANY(:ids)"),
        {"ids": [item.item_id for item in body.items]},
    )
    assert ((game_id, 5) in [tuple(row) for row in origins]) == shown
    marked = [item for item in body.items if item.play_out is not None]
    assert len(marked) == int(shown)
    for item in marked:
        assert item.play_out == PlayOut(arm=play_arm(user_id, item.item_id))
    # A saved-row read marks the same item.
    again = await today_session(db, user_id, NOW, flag)
    assert [i.play_out for i in again.items] == [i.play_out for i in body.items]
    assert await slide_events(db, user_id) == [
        {
            "day": DAY.isoformat(),
            "arm": arm,
            "flag": flag,
            "shown": shown,
            "game_id": str(game_id),
            "ply": 5,
            "idea": None,
        }
    ]


async def test_a_slide_item_keeps_its_idea_on_a_saved_read(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await ready_user(db, api)
    await add_slide_game(db, user_id)
    body = await today_session(db, user_id, NOW, True)
    await db.execute(
        text(
            'UPDATE events SET props = props || \'{"idea": "pair"}\' '
            "WHERE user_id = :u AND name = 'slide_item'"
        ),
        {"u": user_id},
    )

    again = await today_session(db, user_id, NOW, True)

    assert all(item.slide_idea is None for item in body.items)
    ideas = [item.slide_idea for item in again.items if item.slide_idea is not None]
    assert ideas == (["pair"] if slide_arm(user_id) == "slide" else [])


async def test_no_slide_logs_no_event(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await ready_user(db, api)

    await today_session(db, user_id, NOW, True)

    assert await slide_events(db, user_id) == []


# Item mix by slide share (c9 shape D, arm G15)


async def mix_events(db: AsyncConnection, user_id: UUID) -> list[dict[str, Any]]:
    result = await db.execute(
        text("SELECT props FROM events WHERE user_id = :u AND name = 'slide_mix'"),
        {"u": user_id},
    )
    return [row.props for row in result]


@pytest.mark.parametrize("flag", [True, False])
async def test_a_build_logs_the_slide_share_in_both_arms(
    db: AsyncConnection, api: httpx.AsyncClient, flag: bool
) -> None:
    user_id = await ready_user(db, api)
    await add_slide_game(db, user_id)

    await today_session(db, user_id, NOW, flag)

    arm = mix_arm(user_id)
    assert await mix_events(db, user_id) == [
        {
            "day": DAY.isoformat(),
            "arm": arm,
            "flag": flag,
            "applied": flag and arm == "mix",
            "games": 1,
            "slide_games": 1,
            "sudden_games": 0,
            "positional": int(flag and slide_arm(user_id) == "slide"),
        }
    ]


async def test_no_games_log_no_slide_share(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await ready_user(db, api)

    await today_session(db, user_id, NOW, True)

    assert await mix_events(db, user_id) == []
