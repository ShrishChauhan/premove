"""Recurrence counts, the coach memory line and `GET /items/{item_id}/memory` (G7)."""

import json
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from conftest import sign_in
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_session_store import insert_game, insert_session

from premove.puzzles.memory import Miss, Recurrence, memory_line, recurrence

# White to move. The knight forks king and rook: b5c7, the king steps, c7a8.
FORK = "r3k3/8/8/1N6/8/7q/8/4K3 w - -"
FORK_LINE = ("b5c7", "e8e7", "c7a8")
# White to move. Ra8 mates on the back rank: mate in one and back-rank mate.
BACK_RANK = "6k1/5ppp/8/8/8/8/8/R5K1 w - -"
BACK_RANK_LINE = ("a1a8",)
QUIET = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -"
GAMES = [uuid4() for _ in range(4)]


def miss(game: int, ply: int, epd: str = FORK, line: tuple[str, ...] = FORK_LINE) -> Miss:
    return Miss(game_id=GAMES[game], ply=ply, epd=epd, best_line=line)


# Recurrence, pure


def test_recurrence_counts_games_not_moves() -> None:
    misses = [miss(0, 45), miss(0, 21), miss(1, 30), miss(2, 9, QUIET, ("e2e4",))]
    assert recurrence(misses, {"fork"}) == Recurrence(theme="fork", count=2, last_move=23)


def test_the_newest_miss_names_the_move() -> None:
    misses = [miss(0, 9, QUIET, ("e2e4",)), miss(1, 12), miss(2, 40)]
    assert recurrence(misses, {"fork"}) == Recurrence(theme="fork", count=2, last_move=6)


def test_no_shared_theme_is_no_recurrence() -> None:
    assert recurrence([miss(0, 45)], {"pin", "skewer"}) is None
    assert recurrence([], {"fork"}) is None
    assert recurrence([miss(0, 45)], set()) is None


def test_the_theme_with_the_most_games_wins() -> None:
    misses = [
        miss(0, 45, BACK_RANK, BACK_RANK_LINE),
        miss(1, 30),
        miss(2, 20),
    ]
    assert recurrence(misses, {"fork", "mateIn1"}) == Recurrence("fork", 2, 15)


def test_a_tie_goes_to_library_order() -> None:
    misses = [miss(0, 45), miss(1, 30, BACK_RANK, BACK_RANK_LINE)]
    # mateIn1 comes before backRankMate and fork in the library.
    found = recurrence(misses, {"fork", "backRankMate", "mateIn1"})
    assert found == Recurrence("mateIn1", 1, 15)


def test_an_illegal_line_is_skipped() -> None:
    misses = [miss(0, 45, FORK, ("b5b8",)), miss(1, 30)]
    assert recurrence(misses, {"fork"}) == Recurrence("fork", 1, 15)


# Memory line, pure


def test_two_or_more_misses_read_as_a_count() -> None:
    assert memory_line("Fork", 3, 50, 23) == (
        "Fork: you missed this idea in 3 of your last 50 games. The latest was move 23."
    )


def test_one_miss_reads_once() -> None:
    assert memory_line("Fork", 1, 50, 23) == (
        "Fork: you missed this idea once in your last 50 games, on move 23."
    )


def test_one_game_reads_your_last_game() -> None:
    assert (
        memory_line("Pin", 1, 1, 8)
        == "Pin: you missed this idea once in your last game, on move 8."
    )


def test_no_miss_is_no_line() -> None:
    assert memory_line("Fork", 0, 50, 23) is None


# Route, with the database

DAY = date(2026, 12, 10)
T0 = datetime(2026, 12, 1, 12, tzinfo=UTC)


async def insert_line_move(
    db: AsyncConnection,
    game_id: UUID,
    ply: int,
    epd: str,
    line: tuple[str, ...],
    classification: str = "mistake",
) -> None:
    """One owner move whose first engine line is `line`."""
    await db.execute(
        text(
            "INSERT INTO move_analysis (game_id, ply, epd, move_uci, best_move_uci, eval_cp,"
            " classification, lines)"
            " VALUES (:game_id, :ply, :epd, :move, :best, -200, :classification,"
            " CAST(:lines AS jsonb))"
        ),
        {
            "game_id": game_id,
            "ply": ply,
            "epd": epd,
            "move": "e1d1" if epd != QUIET else "a2a3",
            "best": line[0],
            "classification": classification,
            "lines": json.dumps([{"eval": {"kind": "cp", "cp": 300}, "pv": list(line)}]),
        },
    )


async def insert_own_item(db: AsyncConnection, game_id: UUID, ply: int) -> UUID:
    item_id: UUID = (
        await db.execute(
            text(
                "INSERT INTO items (source, kind, epd, solution_uci, origin_game_id, origin_ply)"
                " VALUES ('user_game', 'better_move', :epd, ARRAY['b5c7'], :game_id, :ply)"
                " RETURNING id"
            ),
            {"epd": FORK, "game_id": game_id, "ply": ply},
        )
    ).scalar_one()
    return item_id


async def account_of(db: AsyncConnection, user_id: UUID) -> UUID:
    account: UUID = (
        await db.execute(text("SELECT id FROM linked_accounts WHERE user_id = :u"), {"u": user_id})
    ).scalar_one()
    return account


async def fork_history(db: AsyncConnection, user_id: UUID) -> UUID:
    """Four analyzed games. Three hold a fork miss, plus the item's own move. Returns the item."""
    account = await account_of(db, user_id)
    games = [await insert_game(db, account, T0 + timedelta(days=d)) for d in range(4)]
    newest = games[-1]
    await insert_line_move(db, newest, 51, FORK, FORK_LINE)
    await insert_line_move(db, newest, 45, FORK, FORK_LINE, "blunder")
    await insert_line_move(db, games[2], 21, FORK, FORK_LINE)
    await insert_line_move(db, games[1], 7, FORK, FORK_LINE, "inaccuracy")
    await insert_line_move(db, games[0], 33, FORK, FORK_LINE)
    return await insert_own_item(db, newest, 51)


@pytest.mark.anyio
async def test_memory_counts_the_users_misses(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)
    item_id = await fork_history(db, user_id)
    await insert_session(db, user_id, DAY, [item_id])

    response = await api.get(f"/items/{item_id}/memory")

    assert response.status_code == 200, response.text
    # The item's own move and the inaccuracy do not count.
    assert response.json() == {
        "line": "Fork: you missed this idea in 3 of your last 4 games. The latest was move 23."
    }


@pytest.mark.anyio
async def test_memory_without_a_shared_miss_has_no_line(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)
    account = await account_of(db, user_id)
    game = await insert_game(db, account, T0)
    await insert_line_move(db, game, 10, QUIET, ("e2e4",), "blunder")
    item_id = await insert_own_item(db, game, 30)
    await insert_session(db, user_id, DAY, [item_id])

    response = await api.get(f"/items/{item_id}/memory")

    assert response.status_code == 200
    assert response.json() == {"line": None}


@pytest.mark.anyio
async def test_memory_needs_the_item_in_a_user_session(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    other = await sign_in(db, api, "Other")
    item_id = await fork_history(db, other)
    await insert_session(db, other, DAY, [item_id])
    await sign_in(db, api, "Magnus")

    assert (await api.get(f"/items/{item_id}/memory")).status_code == 404
    assert (await api.get(f"/items/{uuid4()}/memory")).status_code == 404
