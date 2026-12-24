import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from session_builders import BLACK_CAPTURE, CAPTURE, WHITE_POSITIONS, puzzle_pool
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.sessions import SessionExists, compose, load_inputs, save_session, targets
from premove.sessions.candidates import is_conversion_miss
from premove.sessions.store import (
    POOL_ABOVE,
    POOL_BELOW,
    POOL_THEMED,
    RecentMoves,
    _move_item_ids,
    active_focus,
    recent_moves,
)
from premove.sessions.success_target import success_target
from premove.sessions.types import DueRetest, PlannedItem, PuzzleRow, Role
from premove_chess import Cp, Mate, mover_drop

pytestmark = pytest.mark.anyio

DAY = date(2026, 11, 24)
NOON = datetime(2026, 11, 24, 12, tzinfo=UTC)
START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
EPD_AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq -"


# Builders. Each inserts one row and returns its id.


async def insert_user(db: AsyncConnection, name: str = "magnus") -> tuple[UUID, UUID]:
    """A user with one Lichess account. Returns (user id, linked account id)."""
    user_id: UUID = (
        await db.execute(text("INSERT INTO users DEFAULT VALUES RETURNING id"))
    ).scalar_one()
    account_id: UUID = (
        await db.execute(
            text(
                "INSERT INTO linked_accounts (user_id, provider, provider_user_id, username)"
                " VALUES (:user_id, 'lichess', :name, :name) RETURNING id"
            ),
            {"user_id": user_id, "name": name},
        )
    ).scalar_one()
    return user_id, account_id


async def insert_game(
    db: AsyncConnection,
    account_id: UUID,
    played_at: datetime,
    *,
    rating: int | None = None,
    color: str = "white",
    analyzed: bool = True,
) -> UUID:
    game_id: UUID = (
        await db.execute(
            text(
                "INSERT INTO games (linked_account_id, provider_game_id, played_at, speed, color,"
                " result, game_key, rating, analyzed_at, engine_sha256)"
                " VALUES (:account, :pgid, :played_at, 'blitz', :color, 'loss', :key, :rating,"
                " :analyzed_at, :sha)"
                " RETURNING id"
            ),
            {
                "account": account_id,
                "pgid": f"g{played_at.timestamp():.0f}{color}",
                "played_at": played_at,
                "color": color,
                "key": f"lichess/g{played_at.timestamp():.0f}",
                "rating": rating,
                "analyzed_at": played_at if analyzed else None,
                "sha": "0" * 64 if analyzed else None,
            },
        )
    ).scalar_one()
    return game_id


def cp(value: int) -> dict[str, Any]:
    return {"kind": "cp", "cp": value}


def mate(value: int) -> dict[str, Any]:
    return {"kind": "mate", "mate": value}


async def insert_move(
    db: AsyncConnection,
    game_id: UUID,
    ply: int,
    *,
    epd: str = CAPTURE,
    move: str = "f1c4",
    best: str = "f3e5",
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    classification: str = "mistake",
    tags: Sequence[str] = (),
) -> None:
    """One owner move. `before` is the first line's eval, `after` the stored eval."""
    after = after or cp(-100)
    lines = [{"eval": before or cp(0), "pv": [best]}]
    await db.execute(
        text(
            "INSERT INTO move_analysis (game_id, ply, epd, move_uci, best_move_uci, eval_cp,"
            " mate, classification, tags, lines)"
            " VALUES (:game_id, :ply, :epd, :move, :best, :eval_cp, :mate, :classification,"
            " :tags, CAST(:lines AS jsonb))"
        ),
        {
            "game_id": game_id,
            "ply": ply,
            "epd": epd,
            "move": move,
            "best": best,
            "eval_cp": after.get("cp"),
            "mate": after.get("mate"),
            "classification": classification,
            "tags": list(tags),
            "lines": json.dumps(lines),
        },
    )


async def insert_puzzles(db: AsyncConnection, puzzles: Sequence[PuzzleRow]) -> None:
    await db.execute(
        text(
            "INSERT INTO lichess_puzzles"
            " (puzzle_id, fen, moves, rating, rating_deviation, popularity, nb_plays, themes)"
            " VALUES (:puzzle_id, :fen, :moves, :rating, 80, 90, 1000, :themes)"
        ),
        [
            {
                "puzzle_id": p.puzzle_id,
                "fen": p.fen,
                "moves": list(p.moves),
                "rating": p.rating,
                "themes": list(p.themes),
            }
            for p in puzzles
        ],
    )


def puzzle(puzzle_id: str, rating: int, themes: tuple[str, ...] = ()) -> PuzzleRow:
    return PuzzleRow(puzzle_id, START_FEN, ("e2e4", "e7e5"), rating, themes)


async def insert_puzzle_item(db: AsyncConnection, puzzle_id: str, rating: int = 1500) -> UUID:
    await insert_puzzles(db, [puzzle(puzzle_id, rating)])
    item_id: UUID = (
        await db.execute(
            text(
                "INSERT INTO items (source, kind, epd, solution_uci, puzzle_id, rating)"
                " VALUES ('lichess_puzzle', 'puzzle', :epd, ARRAY['e7e5'], :id, :rating)"
                " RETURNING id"
            ),
            {"epd": EPD_AFTER_E4, "id": puzzle_id, "rating": rating},
        )
    ).scalar_one()
    return item_id


async def insert_game_item(db: AsyncConnection, game_id: UUID, ply: int) -> UUID:
    item_id: UUID = (
        await db.execute(
            text(
                "INSERT INTO items (source, kind, epd, solution_uci, origin_game_id, origin_ply)"
                " VALUES ('user_game', 'better_move', :epd, ARRAY['f3e5'], :game_id, :ply)"
                " RETURNING id"
            ),
            {"epd": CAPTURE, "game_id": game_id, "ply": ply},
        )
    ).scalar_one()
    return item_id


async def insert_session(
    db: AsyncConnection, user_id: UUID, day: date, item_ids: Sequence[UUID]
) -> UUID:
    session_id: UUID = (
        await db.execute(
            text(
                "INSERT INTO sessions (user_id, scheduled_for, status, item_ids, item_roles)"
                " VALUES (:user_id, :day, 'scheduled', :item_ids, :roles) RETURNING id"
            ),
            {
                "user_id": user_id,
                "day": day,
                "item_ids": list(item_ids),
                "roles": ["core"] * len(item_ids),
            },
        )
    ).scalar_one()
    return session_id


async def insert_attempt(
    db: AsyncConnection,
    user_id: UUID,
    session_id: UUID,
    item_id: UUID,
    *,
    correct: bool,
    created_at: datetime,
    skipped: bool = False,
    hints_used: int = 0,
    confidence: str | None = None,
) -> None:
    await db.execute(
        text(
            "INSERT INTO attempts (user_id, session_id, item_id, correct, hints_used, time_ms,"
            " skipped, created_at, confidence)"
            " VALUES (:user_id, :session_id, :item_id, :correct, :hints, 1000, :skipped, :at,"
            " :confidence)"
        ),
        {
            "user_id": user_id,
            "session_id": session_id,
            "item_id": item_id,
            "correct": correct,
            "hints": hints_used,
            "skipped": skipped,
            "at": created_at,
            "confidence": confidence,
        },
    )


async def solve(
    db: AsyncConnection, user_id: UUID, item_id: UUID, day: date, *, correct: bool = True
) -> None:
    """Puts the item in a session of the user on `day` and records one attempt."""
    session_id = await insert_session(db, user_id, day, [item_id])
    at = datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
    await insert_attempt(db, user_id, session_id, item_id, correct=correct, created_at=at)


def hours_ago(hours: int) -> datetime:
    return NOON - timedelta(hours=hours)


@contextmanager
def counted(db: AsyncConnection, *, parameters: bool = False) -> Iterator[list[Any]]:
    """Records every SQL statement the connection sends, with its parameters if asked."""
    statements: list[Any] = []

    def record(*args: Any) -> None:
        statements.append((args[2], args[3]) if parameters else args[2])

    event.listen(db.sync_connection, "before_cursor_execute", record)
    try:
        yield statements
    finally:
        event.remove(db.sync_connection, "before_cursor_execute", record)


# load_inputs


async def test_game_ratings_newest_first_without_missing(db: AsyncConnection) -> None:
    user_id, account_id = await insert_user(db)
    for hours in range(22):
        await insert_game(db, account_id, hours_ago(hours), rating=1000 + hours, analyzed=False)
    await insert_game(db, account_id, hours_ago(100), rating=None)
    _, other_account = await insert_user(db, "hikaru")
    await insert_game(db, other_account, NOON, rating=2800)

    inputs = await load_inputs(db, user_id, DAY)

    assert inputs.game_ratings == tuple(range(1000, 1020))


async def test_chesscom_ratings_map_to_the_lichess_scale(db: AsyncConnection) -> None:
    user_id, lichess_account = await insert_user(db)
    chesscom_account: UUID = (
        await db.execute(
            text(
                "INSERT INTO linked_accounts (user_id, provider, provider_user_id, username)"
                " VALUES (:user_id, 'chesscom', 'magnus', 'magnus') RETURNING id"
            ),
            {"user_id": user_id},
        )
    ).scalar_one()
    await insert_game(db, chesscom_account, hours_ago(1), rating=550)
    await insert_game(db, lichess_account, hours_ago(2), rating=1500)

    inputs = await load_inputs(db, user_id, DAY)

    # Chess.com blitz 550 sits at 1125 on the Lichess blitz scale (test_rating_map).
    assert inputs.game_ratings == (1125, 1500)


async def test_moves_come_from_the_newest_20_analyzed_games(db: AsyncConnection) -> None:
    user_id, account_id = await insert_user(db)
    games = [await insert_game(db, account_id, hours_ago(hours)) for hours in range(21)]
    for game_id in games:
        await insert_move(db, game_id, 1)
    pending = await insert_game(db, account_id, NOON + timedelta(hours=1), analyzed=False)
    await insert_move(db, pending, 1)

    inputs = await load_inputs(db, user_id, DAY)

    assert {move.game_id for move in inputs.moves} == set(games[:20])
    assert inputs.moves[0].played_at == NOON


async def test_eval_before_comes_from_the_first_line(db: AsyncConnection) -> None:
    user_id, account_id = await insert_user(db)
    game_id = await insert_game(db, account_id, NOON)
    epd, move, best = WHITE_POSITIONS[0]
    await insert_move(db, game_id, 1, epd=epd, move=move, best=best, before=cp(40), after=cp(-50))
    epd, move, best = WHITE_POSITIONS[1]
    await insert_move(db, game_id, 3, epd=epd, move=move, best=best, before=mate(4), after=cp(90))

    inputs = await load_inputs(db, user_id, DAY)

    evals = [(move.ply, move.eval_before, move.eval_after) for move in inputs.moves]
    assert evals == [(1, Cp(40), Cp(-50)), (3, Mate(4), Cp(90))]
    assert [(move.move_uci, move.best_move_uci) for move in inputs.moves] == [
        (WHITE_POSITIONS[0][1], WHITE_POSITIONS[0][2]),
        (WHITE_POSITIONS[1][1], WHITE_POSITIONS[1][2]),
    ]


async def test_black_owner_evals_stay_in_white_view(db: AsyncConnection) -> None:
    # Hand check: Black is better by 300 cp, so White's win chance is 24.9 and Black's 75.1.
    # After the move the eval is 0: 50 each. Black dropped 25.1 points, from a win to a draw.
    user_id, account_id = await insert_user(db)
    game_id = await insert_game(db, account_id, NOON, color="black")
    await insert_move(
        db, game_id, 2, epd=BLACK_CAPTURE, move="g8f6", best="e5d4", before=cp(-300), after=cp(0)
    )

    (move,) = (await load_inputs(db, user_id, DAY)).moves

    assert (move.eval_before, move.eval_after) == (Cp(-300), Cp(0))
    assert mover_drop(move.epd, move.eval_before, move.eval_after) == pytest.approx(25.1, abs=0.1)
    assert is_conversion_miss(move)


async def test_a_move_used_in_the_last_14_days_is_left_out(db: AsyncConnection) -> None:
    user_id, account_id = await insert_user(db)
    other_id, _ = await insert_user(db, "hikaru")
    game_id = await insert_game(db, account_id, NOON)
    for ply in (1, 3, 5):
        await insert_move(db, game_id, ply)
    await insert_session(
        db, user_id, DAY - timedelta(days=13), [await insert_game_item(db, game_id, 1)]
    )
    await insert_session(
        db, user_id, DAY - timedelta(days=15), [await insert_game_item(db, game_id, 3)]
    )
    await insert_session(db, other_id, DAY, [await insert_game_item(db, game_id, 5)])

    inputs = await load_inputs(db, user_id, DAY)

    assert [move.ply for move in inputs.moves] == [3, 5]


async def test_a_solved_move_stays_out_at_any_age(db: AsyncConnection) -> None:
    user_id, account_id = await insert_user(db)
    game_id = await insert_game(db, account_id, NOON)
    for ply in (1, 3):
        await insert_move(db, game_id, ply)
    await solve(db, user_id, await insert_game_item(db, game_id, 1), DAY - timedelta(days=300))
    await solve(
        db,
        user_id,
        await insert_game_item(db, game_id, 3),
        DAY - timedelta(days=301),
        correct=False,
    )

    inputs = await load_inputs(db, user_id, DAY)

    assert [move.ply for move in inputs.moves] == [3]


async def test_inputs_carry_the_stored_offset_and_the_arm(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    await db.execute(
        text("UPDATE users SET elo_offset = -42.5, elo_attempts = 3 WHERE id = :id"),
        {"id": user_id},
    )

    inputs = await load_inputs(db, user_id, DAY)

    assert (inputs.elo_offset, inputs.success) == (-42.5, success_target(user_id))


async def test_pool_carries_the_stored_item_rating(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    core = round(targets(1500, success_target(user_id)).core)
    rated = await insert_puzzle_item(db, "rated", rating=core)
    await db.execute(
        text("UPDATE items SET elo = :elo, elo_attempts = 1 WHERE id = :id"),
        {"elo": core - 25.5, "id": rated},
    )
    await insert_puzzles(db, [puzzle("plain", core)])

    pool = {p.puzzle_id: p for p in (await load_inputs(db, user_id, DAY)).puzzles}

    assert (pool["rated"].elo, pool["rated"].strength) == (core - 25.5, core - 25.5)
    assert (pool["plain"].elo, pool["plain"].strength) == (None, core)


async def test_solved_items_keep_the_newest_correct_attempt(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    solved = await insert_puzzle_item(db, "p0001")
    missed = await insert_puzzle_item(db, "p0002")
    for days, hours, correct in ((3, 30, True), (2, 20, True), (1, 10, False)):
        session_id = await insert_session(db, user_id, DAY - timedelta(days=days), [solved])
        await insert_attempt(
            db, user_id, session_id, solved, correct=correct, created_at=hours_ago(hours)
        )
    await insert_attempt(db, user_id, session_id, missed, correct=False, created_at=NOON)

    (item,) = (await load_inputs(db, user_id, DAY)).solved

    assert (item.item_id, item.source, item.last_solved_at) == (
        solved,
        "lichess_puzzle",
        hours_ago(20),
    )
    assert (item.epd, item.solution_uci) == (EPD_AFTER_E4, ("e7e5",))


async def test_an_item_solved_at_step_3_returns_after_3_days(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    due = await insert_puzzle_item(db, "p0001")
    fresh = await insert_puzzle_item(db, "p0002")
    retried = await insert_puzzle_item(db, "p0003")
    for item_id, days in ((due, 4), (fresh, 1), (retried, 5)):
        session_id = await insert_session(db, user_id, DAY - timedelta(days=days), [item_id])
        await insert_attempt(
            db,
            user_id,
            session_id,
            item_id,
            correct=False,
            created_at=hours_ago(24 * days),
            hints_used=3,
        )
    # A newer attempt below step 3 ends the return.
    session_id = await insert_session(db, user_id, DAY - timedelta(days=2), [retried])
    await insert_attempt(
        db, user_id, session_id, retried, correct=False, created_at=hours_ago(48), hints_used=1
    )

    (item,) = (await load_inputs(db, user_id, DAY)).returning

    assert (item.item_id, item.source, item.last_solved_at) == (
        due,
        "lichess_puzzle",
        hours_ago(96),
    )
    assert (item.epd, item.solution_uci) == (EPD_AFTER_E4, ("e7e5",))


async def test_a_sure_miss_and_a_guessed_solve_return(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    sure_miss = await insert_puzzle_item(db, "p0001")
    guessed = await insert_puzzle_item(db, "p0002")
    sure_solve = await insert_puzzle_item(db, "p0003")
    for item_id, days, correct, confidence in (
        (sure_miss, 8, False, "sure"),
        (guessed, 3, True, "guess"),
        (sure_solve, 9, True, "sure"),
    ):
        session_id = await insert_session(db, user_id, DAY - timedelta(days=days), [item_id])
        await insert_attempt(
            db,
            user_id,
            session_id,
            item_id,
            correct=correct,
            created_at=hours_ago(24 * days),
            confidence=confidence,
        )

    returning = (await load_inputs(db, user_id, DAY)).returning

    assert [item.item_id for item in returning] == [sure_miss, guessed]


async def test_another_users_step_3_attempt_does_not_return(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    other_id, _ = await insert_user(db, "hikaru")
    item_id = await insert_puzzle_item(db, "p0001")
    session_id = await insert_session(db, other_id, DAY - timedelta(days=5), [item_id])
    await insert_attempt(
        db, other_id, session_id, item_id, correct=False, created_at=hours_ago(120), hints_used=3
    )

    assert (await load_inputs(db, user_id, DAY)).returning == ()


async def test_used_puzzles_come_from_the_last_180_days(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    other_id, _ = await insert_user(db, "hikaru")
    core = round(targets(1500, success_target(user_id)).core)
    for puzzle_id, days in (("old01", 181), ("mid01", 100), ("new01", 1)):
        item_id = await insert_puzzle_item(db, puzzle_id, rating=core)
        await insert_session(db, user_id, DAY - timedelta(days=days), [item_id])
    await insert_session(db, other_id, DAY, [await insert_puzzle_item(db, "other")])

    inputs = await load_inputs(db, user_id, DAY)

    assert inputs.used_puzzle_ids == {"mid01", "new01"}
    pool_ids = {p.puzzle_id for p in inputs.puzzles}
    assert "old01" in pool_ids
    assert pool_ids.isdisjoint({"mid01", "new01"})


async def test_another_users_history_on_a_shared_item_does_not_count(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    other_id, _ = await insert_user(db, "hikaru")
    shared = await insert_puzzle_item(db, "p0001", rating=1700)
    await solve(db, other_id, shared, DAY - timedelta(days=1))

    inputs = await load_inputs(db, user_id, DAY)

    assert inputs.solved == ()
    assert inputs.elo_offset == 0
    assert inputs.used_puzzle_ids == frozenset()
    assert "p0001" in {p.puzzle_id for p in inputs.puzzles}


async def test_pool_holds_the_puzzles_nearest_each_target(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    await insert_puzzles(db, [puzzle(f"g{rating:04d}", rating) for rating in range(400, 2400, 2)])
    goal = targets(1500, success_target(user_id))
    goals = (goal.warm_up, goal.core, goal.stretch, goal.close)

    pool = (await load_inputs(db, user_id, DAY)).puzzles

    per_target = POOL_ABOVE + POOL_BELOW + POOL_THEMED
    assert len(pool) <= 4 * per_target
    assert len({p.puzzle_id for p in pool}) == len(pool)
    assert all(min(abs(p.rating - g) for g in goals) <= 2 * POOL_ABOVE for p in pool)
    for g in goals:
        nearest = min(range(400, 2400, 2), key=lambda rating: abs(rating - g))
        assert f"g{nearest:04d}" in {p.puzzle_id for p in pool}


async def test_pool_leaves_out_used_puzzles(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    core = round(targets(1500, success_target(user_id)).core)
    used = await insert_puzzle_item(db, "used1", rating=core)
    await insert_session(db, user_id, DAY - timedelta(days=100), [used])
    await insert_puzzles(db, [puzzle("fresh", core)])

    pool_ids = {p.puzzle_id for p in (await load_inputs(db, user_id, DAY)).puzzles}

    assert "fresh" in pool_ids
    assert "used1" not in pool_ids


async def test_pool_ignores_another_users_used_puzzles(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    other_id, _ = await insert_user(db, "hikaru")
    core = round(targets(1500, success_target(user_id)).core)
    await insert_session(db, other_id, DAY, [await insert_puzzle_item(db, "their1", rating=core)])

    pool_ids = {p.puzzle_id for p in (await load_inputs(db, user_id, DAY)).puzzles}

    assert "their1" in pool_ids


async def test_pool_query_does_not_grow_with_used_puzzles(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    await insert_puzzles(db, [puzzle(f"g{rating:04d}", rating) for rating in range(800, 2000, 20)])

    async def pool_statement() -> tuple[str, int]:
        with counted(db, parameters=True) as statements:
            await load_inputs(db, user_id, DAY)
        sql, params = next(s for s in statements if "lichess_puzzles" in s[0])
        return sql, len(params)

    before = await pool_statement()
    item_ids = [await insert_puzzle_item(db, f"u{n:04d}") for n in range(40)]
    await insert_session(db, user_id, DAY - timedelta(days=3), item_ids)

    assert await pool_statement() == before


async def test_pool_adds_themed_puzzles_beyond_the_nearest(db: AsyncConnection) -> None:
    user_id, account_id = await insert_user(db)
    game_id = await insert_game(db, account_id, NOON)
    await insert_move(db, game_id, 1, tags=["motif:hangs-piece"])
    core = round(targets(1500, success_target(user_id)).core)
    # Dense plain puzzles fill the nearest slots of the core and stretch targets.
    await insert_puzzles(db, [puzzle(f"g{r:04d}", r) for r in range(core - 80, 1601)])
    await insert_puzzles(
        db, [puzzle("hang1", core + 95, ("hangingPiece",)), puzzle("fork1", core + 95, ("fork",))]
    )

    pool_ids = {p.puzzle_id for p in (await load_inputs(db, user_id, DAY)).puzzles}

    assert "hang1" in pool_ids
    assert "fork1" not in pool_ids


async def insert_focus(
    db: AsyncConnection,
    user_id: UUID,
    focus: str,
    starts_on: date,
    agreed_at: datetime,
) -> None:
    """One agreed focus for 7 days from `starts_on`."""
    await db.execute(
        text(
            "INSERT INTO user_focus (user_id, focus, source, misses, starts_on, ends_on,"
            " agreed_at) VALUES (:user_id, :focus, 'proposed', 2, :starts_on, :ends_on,"
            " :agreed_at)"
        ),
        {
            "user_id": user_id,
            "focus": focus,
            "starts_on": starts_on,
            "ends_on": starts_on + timedelta(days=6),
            "agreed_at": agreed_at,
        },
    )


async def test_store_leaves_focus_empty_without_a_row(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)

    assert (await load_inputs(db, user_id, DAY)).focus is None


async def test_load_inputs_carries_the_active_focus(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    await insert_focus(db, user_id, "which_blunder", DAY - timedelta(days=2), hours_ago(48))

    assert (await load_inputs(db, user_id, DAY)).focus == "which_blunder"


async def test_active_focus_covers_seven_days(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    await insert_focus(db, user_id, "conversion", DAY, hours_ago(1))

    assert await active_focus(db, user_id, DAY - timedelta(days=1)) is None
    assert await active_focus(db, user_id, DAY) == "conversion"
    assert await active_focus(db, user_id, DAY + timedelta(days=6)) == "conversion"
    assert await active_focus(db, user_id, DAY + timedelta(days=7)) is None


async def test_the_newest_agreed_focus_wins(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    await insert_focus(db, user_id, "conversion", DAY - timedelta(days=3), hours_ago(72))
    await insert_focus(db, user_id, "anything_here", DAY - timedelta(days=1), hours_ago(24))

    assert await active_focus(db, user_id, DAY) == "anything_here"


async def test_another_users_focus_is_ignored(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    other, _ = await insert_user(db, "hikaru")
    await insert_focus(db, other, "conversion", DAY, hours_ago(1))

    assert await active_focus(db, user_id, DAY) is None


async def test_recent_moves_keep_used_and_solved_moves(db: AsyncConnection) -> None:
    user_id, account_id = await insert_user(db)
    game_id = await insert_game(db, account_id, NOON)
    await insert_move(db, game_id, 1)
    await solve(db, user_id, await insert_game_item(db, game_id, 1), DAY - timedelta(days=1))

    assert [move.ply for move in (await recent_moves(db, user_id)).moves] == [1]
    assert (await load_inputs(db, user_id, DAY)).moves == ()


async def test_recent_moves_count_the_analyzed_games(db: AsyncConnection) -> None:
    user_id, account_id = await insert_user(db)
    for hours in range(3):
        await insert_move(db, await insert_game(db, account_id, hours_ago(hours)), 1)
    await insert_move(db, await insert_game(db, account_id, hours_ago(5), analyzed=False), 1)

    recent = await recent_moves(db, user_id)

    assert (recent.games, len(recent.moves)) == (3, 3)


async def test_recent_moves_cap_the_game_count(db: AsyncConnection) -> None:
    user_id, account_id = await insert_user(db)
    for hours in range(21):
        await insert_move(db, await insert_game(db, account_id, hours_ago(hours)), 1)

    recent = await recent_moves(db, user_id)

    assert (recent.games, len(recent.moves)) == (20, 20)


async def test_recent_moves_without_owner_moves_count_no_games(db: AsyncConnection) -> None:
    user_id, account_id = await insert_user(db)
    await insert_game(db, account_id, NOON)

    assert await recent_moves(db, user_id) == RecentMoves(games=0, moves=())


async def test_load_inputs_runs_ten_queries(db: AsyncConnection) -> None:
    user_id, account_id = await insert_user(db)
    game_id = await insert_game(db, account_id, NOON, rating=1500)
    await insert_move(db, game_id, 1, tags=["motif:hangs-piece"])
    await solve(db, user_id, await insert_puzzle_item(db, "p0001"), DAY - timedelta(days=1))

    with counted(db) as statements:
        await load_inputs(db, user_id, DAY)

    assert len(statements) == 10


async def test_load_inputs_reads_a_due_card_and_its_siblings(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    seed = await insert_puzzle_item(db, "p0002")
    await db.execute(
        text(
            "INSERT INTO retest_cards (user_id, theme, seed_item_id, stability, difficulty,"
            " reviews, lapses, reviewed_on, due_on)"
            " VALUES (:user_id, 'fork', :seed, 1, 5, 0, 0, :reviewed_on, :day)"
        ),
        {"user_id": user_id, "seed": seed, "reviewed_on": DAY - timedelta(days=1), "day": DAY},
    )

    with counted(db) as statements:
        inputs = await load_inputs(db, user_id, DAY)

    assert inputs.retests == (DueRetest("fork", EPD_AFTER_E4, "p0002", ()),)
    assert len(statements) == 11


# save_session


def own_item(game_id: UUID, ply: int, role: Role = "core") -> PlannedItem:
    return PlannedItem(
        role=role,
        kind="better_move",
        source="user_game",
        epd=CAPTURE,
        solution_uci=("f3e5",),
        themes=("motif:hangs-piece",),
        game_id=game_id,
        ply=ply,
    )


def puzzle_planned(puzzle_id: str, role: Role = "core", rating: int = 1500) -> PlannedItem:
    return PlannedItem(
        role=role,
        kind="puzzle",
        source="lichess_puzzle",
        epd=EPD_AFTER_E4,
        solution_uci=("e7e5",),
        themes=("short",),
        puzzle_id=puzzle_id,
        rating=rating,
    )


async def session_row(db: AsyncConnection, session_id: UUID) -> tuple[Any, ...]:
    result = await db.execute(
        text(
            "SELECT user_id, scheduled_for, status, item_ids, item_roles"
            " FROM sessions WHERE id = :id"
        ),
        {"id": session_id},
    )
    return tuple(result.one())


async def item_rows(db: AsyncConnection, item_ids: Sequence[UUID]) -> list[tuple[Any, ...]]:
    result = await db.execute(
        text(
            "SELECT i.kind, i.source, i.puzzle_id, i.rating, i.origin_game_id, i.origin_ply,"
            " i.themes FROM unnest(CAST(:ids AS uuid[])) WITH ORDINALITY AS u(id, n)"
            " JOIN items AS i ON i.id = u.id ORDER BY u.n"
        ),
        {"ids": list(item_ids)},
    )
    return [tuple(row) for row in result]


async def test_save_session_stores_items_and_roles_in_play_order(db: AsyncConnection) -> None:
    user_id, account_id = await insert_user(db)
    game_id = await insert_game(db, account_id, NOON)
    await insert_puzzles(db, [puzzle("p0001", 1200), puzzle("p0002", 1500)])
    reviewed = await insert_puzzle_item(db, "old01")
    close = PlannedItem(
        role="close",
        kind="review",
        source="lichess_puzzle",
        epd=EPD_AFTER_E4,
        solution_uci=("e7e5",),
        item_id=reviewed,
    )
    planned = [
        own_item(game_id, 1, "warm_up"),
        puzzle_planned("p0001", rating=1200),
        puzzle_planned("p0002", "stretch"),
        own_item(game_id, 3),
        close,
    ]

    session_id = await save_session(db, user_id, DAY, planned)

    owner, day, status, item_ids, roles = await session_row(db, session_id)
    assert (owner, day, status) == (user_id, DAY, "scheduled")
    assert roles == ["warm_up", "core", "stretch", "core", "close"]
    assert item_ids[4] == reviewed
    assert await item_rows(db, item_ids) == [
        ("better_move", "user_game", None, None, game_id, 1, ["motif:hangs-piece"]),
        ("puzzle", "lichess_puzzle", "p0001", 1200, None, None, ["short"]),
        ("puzzle", "lichess_puzzle", "p0002", 1500, None, None, ["short"]),
        ("better_move", "user_game", None, None, game_id, 3, ["motif:hangs-piece"]),
        ("puzzle", "lichess_puzzle", "old01", 1500, None, None, []),
    ]


async def test_two_users_share_one_puzzle_item(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    other_id, _ = await insert_user(db, "hikaru")
    await insert_puzzles(db, [puzzle("p0001", 1500)])

    first = await save_session(db, user_id, DAY, [puzzle_planned("p0001")])
    second = await save_session(db, other_id, DAY, [puzzle_planned("p0001")])

    assert (await session_row(db, first))[3] == (await session_row(db, second))[3]
    count = await db.execute(text("SELECT count(*) FROM items"))
    assert count.scalar_one() == 1


async def test_a_returning_move_reuses_its_item(db: AsyncConnection) -> None:
    user_id, account_id = await insert_user(db)
    game_id = await insert_game(db, account_id, NOON)

    first = await save_session(db, user_id, DAY - timedelta(days=15), [own_item(game_id, 1)])
    second = await save_session(db, user_id, DAY, [own_item(game_id, 1)])

    assert (await session_row(db, first))[3] == (await session_row(db, second))[3]


async def test_a_second_save_for_the_day_raises_and_rolls_back(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    await insert_puzzles(db, [puzzle("p0001", 1500), puzzle("p0002", 1500)])
    await save_session(db, user_id, DAY, [puzzle_planned("p0001")])

    with pytest.raises(SessionExists):
        async with db.begin_nested():
            await save_session(db, user_id, DAY, [puzzle_planned("p0002")])

    result = await db.execute(text("SELECT puzzle_id FROM items"))
    assert result.scalars().all() == ["p0001"]


async def test_save_session_needs_an_item(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)

    with pytest.raises(ValueError, match="at least one item"):
        await save_session(db, user_id, DAY, [])


# End to end


async def test_move_item_ids_works_past_the_fifth_run(db: AsyncConnection) -> None:
    _, account_id = await insert_user(db)
    game_id = await insert_game(db, account_id, NOON, rating=1500)
    item = PlannedItem(
        role="core",
        kind="better_move",
        source="user_game",
        epd=EPD_AFTER_E4,
        solution_uci=("e7e5",),
        game_id=game_id,
        ply=1,
    )

    # One row each time, so every run uses the same prepared statement.
    runs = [await _move_item_ids(db, [item]) for _ in range(8)]

    assert runs == [runs[0]] * 8


async def test_planned_session_round_trip(db: AsyncConnection) -> None:
    user_id, account_id = await insert_user(db)
    game_id = await insert_game(db, account_id, NOON, rating=1500)
    for index, (epd, move, best) in enumerate(WHITE_POSITIONS):
        await insert_move(
            db, game_id, 2 * index + 1, epd=epd, move=move, best=best, before=cp(0), after=cp(-150)
        )
    await insert_puzzles(db, puzzle_pool([900 + 50 * i for i in range(14)]))

    first = await load_inputs(db, user_id, DAY)
    planned = compose(first, 10, seed=7)
    await save_session(db, user_id, DAY, planned)
    second = await load_inputs(db, user_id, DAY + timedelta(days=1))

    assert planned[0].role == "warm_up"
    assert planned[-1].role == "close"
    used_moves = {item.ply for item in planned if item.source == "user_game"}
    used_puzzles = {item.puzzle_id for item in planned if item.source == "lichess_puzzle"}
    assert used_moves
    assert used_puzzles
    assert {move.ply for move in second.moves}.isdisjoint(used_moves)
    assert second.used_puzzle_ids == used_puzzles
    assert {p.puzzle_id for p in second.puzzles}.isdisjoint(used_puzzles)
