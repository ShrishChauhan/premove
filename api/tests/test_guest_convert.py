"""Guest attempts become `items` and `attempts` rows once the user's games are stored."""

from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import sign_in
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_chesscom_import import mate_game
from test_chesscom_import import upload as upload_chesscom
from test_games_import import game
from test_guest_upload import UUID_ID, attempt
from test_linked_accounts import link, sign_in_google
from test_sessions_today import add_puzzles, set_up

from premove.sessions.guest import _item_ids, convert_guest_uploads
from premove.sessions.router import utc_now
from premove.sessions.store import save_session
from premove.sessions.types import PlannedItem

pytestmark = pytest.mark.anyio

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
DAY = date(2026, 12, 1)
# 23:30 UTC on Dec 1 is Dec 2 in Kolkata.
LATE = datetime(2026, 12, 1, 23, 30, tzinfo=UTC)
GAME = "AbCd1234"
OTHER_GAME = "ZyXw9876"


@pytest.fixture(autouse=True)
def clock(app: FastAPI) -> None:
    app.dependency_overrides[utc_now] = lambda: NOW


async def guest_upload(
    api: httpx.AsyncClient, attempts: list[dict[str, Any]], username: str = "magnus"
) -> httpx.Response:
    body = {"client_id": str(uuid4()), "report": {"username": username}, "attempts": attempts}
    return await api.post("/guest-upload", json=body)


async def import_games(api: httpx.AsyncClient, *game_ids: str) -> httpx.Response:
    return await api.post("/games/import", json={"lines": [game(g) for g in game_ids]})


async def upload_at(db: AsyncConnection, at: datetime) -> None:
    """Moves every guest upload to `at`, as if the guest played then."""
    await db.execute(text("UPDATE guest_uploads SET created_at = :at"), {"at": at})


async def guest_sessions(db: AsyncConnection) -> list[Any]:
    result = await db.execute(
        text(
            "SELECT id, scheduled_for, status, item_ids, item_roles, completed_at"
            " FROM sessions WHERE guest_upload_id IS NOT NULL ORDER BY created_at"
        )
    )
    return list(result)


async def attempts(db: AsyncConnection) -> list[Any]:
    result = await db.execute(
        text(
            "SELECT a.item_id, a.correct, a.hints_used, a.time_ms, a.skipped, i.kind, i.origin_ply"
            " FROM attempts a JOIN items i ON i.id = a.item_id ORDER BY i.origin_ply, i.kind"
        )
    )
    return list(result)


async def count(db: AsyncConnection, table: str) -> int:
    value: int = (await db.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()
    return value


async def game_id_of(db: AsyncConnection, provider_game_id: str) -> UUID:
    result = await db.execute(
        text("SELECT id FROM games WHERE provider_game_id = :id"), {"id": provider_game_id}
    )
    value: UUID = result.scalar_one()
    return value


# Conversion from the two endpoints


async def test_import_converts_an_upload_that_waited_for_its_game(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)
    sent = [attempt(), attempt(kind="which_blunder", role="core", ply=7, correct=False)]
    assert (await guest_upload(api, sent)).status_code == 201
    # No stored game yet: the upload waits for the next import.
    assert await guest_sessions(db) == []
    await upload_at(db, NOW)

    assert (await import_games(api, GAME)).status_code == 201

    [session] = await guest_sessions(db)
    assert session.scheduled_for == DAY
    assert session.status == "completed"
    assert session.completed_at == NOW
    assert session.item_roles == ["warm_up", "core"]
    kept = [(a.kind, a.origin_ply, a.correct, a.hints_used, a.time_ms) for a in await attempts(db)]
    assert kept == [("better_move", 2, True, 0, 4200), ("which_blunder", 7, False, 0, 4200)]


async def test_guest_upload_after_the_import_converts(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)
    await import_games(api, GAME)

    assert (await guest_upload(api, [attempt()])).status_code == 201

    assert len(await guest_sessions(db)) == 1
    assert await count(db, "attempts") == 1


async def test_a_refused_guest_upload_never_converts(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)
    await import_games(api, GAME)

    assert (await guest_upload(api, [attempt()], username="hikaru")).status_code == 422

    assert await count(db, "sessions") == 0
    assert await count(db, "attempts") == 0


# convert_guest_uploads


async def test_item_ids_works_past_the_fifth_run(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)
    await import_games(api, GAME)
    key = (await game_id_of(db, GAME), 2, "better_move")

    # One row each time, so every run uses the same prepared statement.
    runs = [await _item_ids(db, {key: attempt()}) for _ in range(8)]

    assert runs == [runs[0]] * 8


async def test_attempts_become_rows_once(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)
    await import_games(api, GAME)
    await guest_upload(api, [attempt()])
    before = [await count(db, t) for t in ("items", "sessions", "attempts")]

    assert await convert_guest_uploads(db, user_id) == 0

    assert [await count(db, t) for t in ("items", "sessions", "attempts")] == before == [1, 1, 1]


async def test_attempts_without_a_stored_game_drop(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)
    await guest_upload(api, [attempt(), attempt(game_id=OTHER_GAME, role="core")])

    await import_games(api, GAME)

    [session] = await guest_sessions(db)
    assert session.item_roles == ["warm_up"]
    assert await count(db, "attempts") == 1


async def test_an_upload_with_no_stored_game_waits(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)
    await guest_upload(api, [attempt(game_id=OTHER_GAME)])
    await import_games(api, GAME)
    assert await guest_sessions(db) == []

    await db.execute(text("UPDATE linked_accounts SET last_synced_at = NULL"))
    await import_games(api, OTHER_GAME)

    assert len(await guest_sessions(db)) == 1
    assert await convert_guest_uploads(db, user_id) == 0


async def test_an_upload_without_attempts_makes_no_session(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)
    await import_games(api, GAME)

    await guest_upload(api, [])

    assert await count(db, "sessions") == 0


async def test_a_known_item_is_reused(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api)
    await import_games(api, GAME)
    known: UUID = (
        await db.execute(
            text(
                "INSERT INTO items (source, kind, epd, solution_uci, origin_game_id, origin_ply)"
                " VALUES ('user_game', 'better_move', :epd, ARRAY['d7d5'], :game, 2) RETURNING id"
            ),
            {"epd": attempt()["epd"], "game": await game_id_of(db, GAME)},
        )
    ).scalar_one()

    await guest_upload(api, [attempt()])

    [session] = await guest_sessions(db)
    assert session.item_ids == [known]
    assert await count(db, "items") == 1


async def test_the_close_attempt_adds_no_second_attempt(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)
    await import_games(api, GAME)

    await guest_upload(api, [attempt(), attempt(role="close", correct=False, hints_used=2)])

    [session] = await guest_sessions(db)
    assert session.item_roles == ["warm_up", "close"]
    assert session.item_ids[0] == session.item_ids[1]
    # Only the first try counts, as on the server.
    [only] = await attempts(db)
    assert (only.correct, only.hints_used) == (True, 0)


@pytest.mark.parametrize(
    ("timezone", "day"),
    [("Asia/Kolkata", date(2026, 12, 2)), ("Mars/Olympus_Mons", DAY)],
    ids=["local-day", "unreadable-zone-uses-utc"],
)
async def test_the_session_day_is_the_upload_day_in_the_users_zone(
    db: AsyncConnection, api: httpx.AsyncClient, timezone: str, day: date
) -> None:
    user_id = await sign_in(db, api)
    await guest_upload(api, [attempt()])
    await upload_at(db, LATE)
    await db.execute(
        text("UPDATE users SET timezone = :tz WHERE id = :id"), {"tz": timezone, "id": user_id}
    )

    await import_games(api, GAME)

    [session] = await guest_sessions(db)
    assert session.scheduled_for == day
    assert session.completed_at == LATE


# The guest session next to the daily session


async def test_a_daily_session_shares_the_guest_sessions_day(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)
    await import_games(api, GAME)
    await guest_upload(api, [attempt()])
    await upload_at(db, NOW)
    [guest] = await guest_sessions(db)
    item = PlannedItem(
        role="core",
        kind="review",
        source="user_game",
        epd=attempt()["epd"],
        solution_uci=("d7d5",),
        item_id=guest.item_ids[0],
    )

    daily = await save_session(db, user_id, guest.scheduled_for, [item])

    assert daily != guest.id


async def test_today_never_returns_the_guest_session(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)
    await set_up(db, user_id)
    await add_puzzles(db)
    await guest_upload(api, [attempt()])
    await upload_at(db, NOW)
    await import_games(api, GAME)
    [guest] = await guest_sessions(db)
    assert guest.scheduled_for == DAY

    today = (await api.get("/sessions/today")).json()

    assert today["day"] == DAY.isoformat()
    assert today["status"] == "scheduled"
    assert today["session_id"] not in (None, str(guest.id))


async def test_chesscom_guest_upload_after_the_chesscom_import_converts(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in_google(db, api)
    await link(api, "Fixture_Alpha")
    assert (await upload_chesscom(api, [mate_game(UUID_ID)])).status_code == 201
    body = {
        "client_id": str(uuid4()),
        "report": {"provider": "chesscom", "username": "fixture_alpha"},
        "attempts": [attempt(game_id=UUID_ID)],
    }

    assert (await api.post("/guest-upload", json=body)).status_code == 201

    assert len(await guest_sessions(db)) == 1
    assert await count(db, "attempts") == 1
