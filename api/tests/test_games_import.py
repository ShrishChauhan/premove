import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import pytest
from conftest import sign_in
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.auth.sessions import SESSION_COOKIE
from premove.games.imports import IMPORT_COOLDOWN
from premove.games.schemas import MAX_IMPORT_LINES, MAX_LINE_CHARS
from premove.importer.sync import FIRST_SYNC_MAX_GAMES, NEXT_SYNC_MAX_GAMES, SINCE_OVERLAP
from premove.sessions.router import utc_now

pytestmark = pytest.mark.anyio

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


class Clock:
    """A clock the test moves by hand."""

    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock(app: FastAPI) -> Clock:
    clock = Clock()
    app.dependency_overrides[utc_now] = clock
    return clock


def game(game_id: str, white: str = "magnus", black: str = "hikaru", moves: str = "e4 e5") -> str:
    return json.dumps(
        {
            "id": game_id,
            "variant": "standard",
            "speed": "blitz",
            "status": "resign",
            "createdAt": 1_795_341_600_000,
            "moves": moves,
            "players": {
                "white": {"user": {"name": white, "id": white}},
                "black": {"user": {"name": black, "id": black}},
            },
            "winner": "white",
        }
    )


async def account_of(db: AsyncConnection, user_id: UUID) -> UUID:
    result = await db.execute(
        text("SELECT id FROM linked_accounts WHERE user_id = :user_id"), {"user_id": user_id}
    )
    account_id: UUID = result.scalar_one()
    return account_id


async def last_synced(db: AsyncConnection, user_id: UUID) -> datetime | None:
    result = await db.execute(
        text("SELECT last_synced_at FROM linked_accounts WHERE user_id = :user_id"),
        {"user_id": user_id},
    )
    value: datetime | None = result.scalar_one()
    return value


async def count(db: AsyncConnection, table: str) -> int:
    result = await db.execute(text(f"SELECT count(*) FROM {table}"))
    value: int = result.scalar_one()
    return value


async def post_lines(api: httpx.AsyncClient, lines: list[str]) -> httpx.Response:
    return await api.post("/games/import", json={"lines": lines})


async def test_import_needs_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.get("/games/import")).status_code == 401
    assert (await post_lines(api, [])).status_code == 401


async def test_import_without_lichess_account_is_404(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    user_id = await sign_in(db, api)
    await db.execute(text("DELETE FROM linked_accounts WHERE user_id = :id"), {"id": user_id})

    assert (await api.get("/games/import")).status_code == 404
    assert (await post_lines(api, [])).status_code == 404


async def test_plan_asks_for_100_games_first_then_200_since_the_last_import(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    await sign_in(db, api)

    first = await api.get("/games/import")

    assert first.status_code == 200
    assert first.json() == {"username": "Magnus", "since_ms": None, "max": FIRST_SYNC_MAX_GAMES}

    await post_lines(api, [])
    clock.now = NOW + IMPORT_COOLDOWN
    later = await api.get("/games/import")

    since = int((NOW - SINCE_OVERLAP).timestamp() * 1000)
    assert later.json() == {"username": "Magnus", "since_ms": since, "max": NEXT_SYNC_MAX_GAMES}


async def test_upload_stores_games_and_moves_last_synced(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    user_id = await sign_in(db, api)

    response = await post_lines(api, [game("g1"), game("g2", white="hikaru", black="magnus")])

    assert response.status_code == 201
    assert response.json() == {"new_games": 2, "skipped": 0}
    assert await count(db, "games") == 2
    assert await count(db, "game_exports") == 2
    assert await last_synced(db, user_id) == NOW


async def test_a_second_upload_of_the_same_lines_stores_nothing_new(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    await sign_in(db, api)
    lines = [game("g1"), game("g2")]
    await post_lines(api, lines)
    clock.now = NOW + IMPORT_COOLDOWN

    response = await post_lines(api, lines)

    assert response.status_code == 201
    assert response.json() == {"new_games": 0, "skipped": 0}
    assert await count(db, "games") == 2
    assert await count(db, "game_exports") == 2


async def test_bad_lines_count_as_skipped(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    await sign_in(db, api)
    unfinished = json.loads(game("g3"))
    unfinished["status"] = "started"

    response = await post_lines(
        api, [game("g1"), game("x1", white="carlsen"), "{not json", json.dumps(unfinished)]
    )

    assert response.json() == {"new_games": 1, "skipped": 3}
    assert await count(db, "game_exports") == 1


async def test_a_repeated_line_in_one_upload_stores_one_game(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    await sign_in(db, api)

    response = await post_lines(api, [game("g1"), game("g1", moves="d4 d5")])

    assert response.json() == {"new_games": 1, "skipped": 1}
    result = await db.execute(text("SELECT body FROM game_exports"))
    assert result.scalars().all() == [game("g1")]


async def test_an_empty_upload_moves_last_synced(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    user_id = await sign_in(db, api)

    response = await post_lines(api, [])

    assert response.status_code == 201
    assert response.json() == {"new_games": 0, "skipped": 0}
    assert await last_synced(db, user_id) == NOW


async def test_too_many_lines_is_422(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    await sign_in(db, api)

    response = await post_lines(api, [game(f"g{i}") for i in range(MAX_IMPORT_LINES + 1)])

    assert response.status_code == 422
    assert await count(db, "games") == 0


async def test_a_long_line_is_422(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    await sign_in(db, api)

    response = await post_lines(api, ["x" * (MAX_LINE_CHARS + 1)])

    assert response.status_code == 422


async def test_a_body_over_8_mib_is_413(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    await sign_in(db, api)

    response = await api.post(
        "/games/import",
        content="x" * (8 * 1024 * 1024 + 1),
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 413


async def test_a_second_import_within_the_cooldown_is_429(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    user_id = await sign_in(db, api)
    await post_lines(api, [])
    clock.now = NOW + IMPORT_COOLDOWN - timedelta(seconds=1)

    plan = await api.get("/games/import")
    upload = await post_lines(api, [game("g1")])

    assert plan.status_code == 429
    assert upload.status_code == 429
    assert upload.headers["retry-after"] == "1"
    assert await count(db, "games") == 0
    assert await last_synced(db, user_id) == NOW


async def test_an_import_after_the_cooldown_works(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    await sign_in(db, api)
    await post_lines(api, [])
    clock.now = NOW + IMPORT_COOLDOWN

    assert (await api.get("/games/import")).status_code == 200
    assert (await post_lines(api, [game("g1")])).json() == {"new_games": 1, "skipped": 0}


async def test_a_forged_line_leaves_the_other_players_copy_alone(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    # Decision 1: Hikaru forges the moves of a game he played against Magnus.
    await sign_in(db, api, "Magnus")
    await post_lines(api, [game("g1")])
    magnus = api.cookies[SESSION_COOKIE]
    await sign_in(db, api, "Hikaru")
    assert (await post_lines(api, [game("g1", moves="d4 d5")])).json()["new_games"] == 1
    api.cookies.set(SESSION_COOKIE, magnus)

    pending = await api.get("/games/pending")

    assert [item["export"] for item in pending.json()] == [game("g1")]


async def test_a_game_stored_under_the_old_shared_key_gets_no_second_row(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    # Change 3: rows from before the per-account key keep their key and their stored line.
    account_id = await account_of(db, await sign_in(db, api))
    await db.execute(
        text("INSERT INTO game_exports (key, body) VALUES ('lichess/g1', :body)"),
        {"body": game("g1")},
    )
    await db.execute(
        text(
            "INSERT INTO games (linked_account_id, provider_game_id, played_at, speed, color,"
            " result, game_key) VALUES (:id, 'g1', now(), 'blitz', 'white', 'win', 'lichess/g1')"
        ),
        {"id": account_id},
    )

    response = await post_lines(api, [game("g1")])

    assert response.json() == {"new_games": 0, "skipped": 0}
    assert await count(db, "games") == 1
    result = await db.execute(text("SELECT key FROM game_exports"))
    assert result.scalars().all() == ["lichess/g1"]


async def test_imported_games_are_pending(
    db: AsyncConnection, api: httpx.AsyncClient, clock: Clock
) -> None:
    await sign_in(db, api)
    await post_lines(api, [game("g1")])

    pending = await api.get("/games/pending")

    assert [item["export"] for item in pending.json()] == [game("g1")]
