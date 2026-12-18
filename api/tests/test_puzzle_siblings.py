"""Sibling retrieval from `puzzle_keys` (G7)."""

from datetime import date, timedelta
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_session_store import insert_puzzles, insert_session, insert_user, puzzle

from premove.sessions.store import SIBLINGS, sibling_puzzles
from premove_chess.similarity import Keys

pytestmark = pytest.mark.anyio

DAY = date(2026, 12, 16)
SEED = Keys(themes=("fork", "pin"), structures=("iqp:own",), material="MvQR", phase="endgame")


async def keyed(
    db: AsyncConnection,
    puzzle_id: str,
    rating: int,
    themes: tuple[str, ...],
    *,
    material: str = "RvR",
    structures: tuple[str, ...] = (),
    phase: str = "endgame",
    lichess: tuple[str, ...] = (),
) -> None:
    """One catalog puzzle and its key row."""
    await insert_puzzles(db, [puzzle(puzzle_id, rating, lichess)])
    await db.execute(
        text(
            "INSERT INTO puzzle_keys (puzzle_id, themes, structures, material, phase, version)"
            " VALUES (:id, :themes, :structures, :material, :phase, 1)"
        ),
        {
            "id": puzzle_id,
            "themes": list(themes),
            "structures": list(structures),
            "material": material,
            "phase": phase,
        },
    )


async def ids(db: AsyncConnection, user_id: UUID, seed: Keys = SEED, **kwargs: Any) -> list[str]:
    found = await sibling_puzzles(db, user_id, seed, 1500, DAY, **kwargs)
    return [row.puzzle_id for row in found]


async def test_siblings_share_a_theme_the_phase_and_the_rating_window(
    db: AsyncConnection,
) -> None:
    user_id, _ = await insert_user(db)
    await keyed(db, "in", 1500, ("fork",))
    await keyed(db, "edge", 1700, ("pin", "skewer"))
    await keyed(db, "theme", 1500, ("skewer",))
    await keyed(db, "phase", 1500, ("fork",), phase="middlegame")
    await keyed(db, "rating", 1701, ("fork",))
    await keyed(db, "low", 1299, ("fork",))

    assert await ids(db, user_id) == ["in", "edge"]


async def test_siblings_rank_by_score_then_rating_distance(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    # Score: exact theme set 2, same material 1, a shared structure 1.
    await keyed(db, "zero", 1500, ("fork",))
    await keyed(db, "one", 1450, ("fork",), material="MvQR")
    await keyed(db, "two_far", 1600, ("fork", "pin"))
    await keyed(db, "two_near", 1500, ("fork",), material="MvQR", structures=("iqp:own",))
    await keyed(db, "three", 1690, ("fork", "pin"), material="MvQR")

    assert await ids(db, user_id) == ["three", "two_near", "two_far", "one", "zero"]


async def test_siblings_leave_out_puzzles_from_the_last_180_days(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    other, _ = await insert_user(db, "other")
    for puzzle_id in ("recent", "old", "theirs"):
        await keyed(db, puzzle_id, 1500, ("fork",))

    async def item(puzzle_id: str) -> UUID:
        item_id: UUID = (
            await db.execute(
                text(
                    "INSERT INTO items (source, kind, epd, solution_uci, puzzle_id, rating)"
                    " VALUES ('lichess_puzzle', 'puzzle', :epd, ARRAY['e7e5'], :id, 1500)"
                    " RETURNING id"
                ),
                {"epd": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq -", "id": puzzle_id},
            )
        ).scalar_one()
        return item_id

    await insert_session(db, user_id, DAY - timedelta(days=180), [await item("recent")])
    await insert_session(db, user_id, DAY - timedelta(days=181), [await item("old")])
    await insert_session(db, other, DAY, [await item("theirs")])

    assert sorted(await ids(db, user_id)) == ["old", "theirs"]


async def test_siblings_leave_out_the_seed(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    await keyed(db, "seed", 1500, ("fork", "pin"))
    await keyed(db, "other", 1500, ("fork",))

    assert await ids(db, user_id, exclude="seed") == ["other"]


async def test_a_seed_without_a_theme_has_no_siblings(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    await keyed(db, "any", 1500, ())
    seed = Keys(themes=(), structures=(), material="RvR", phase="endgame")

    assert await ids(db, user_id, seed) == []


async def test_siblings_stop_at_the_limit(db: AsyncConnection) -> None:
    user_id, _ = await insert_user(db)
    for n in range(SIBLINGS + 2):
        await keyed(db, f"p{n:02}", 1500 + n, ("fork",))

    assert await ids(db, user_id) == [f"p{n:02}" for n in range(SIBLINGS)]


async def test_motif_siblings_carry_the_motif_and_rank_by_the_motif_set(
    db: AsyncConnection,
) -> None:
    user_id, _ = await insert_user(db)
    seed = Keys(themes=(), structures=(), material="RvR", phase="endgame")
    both = ("sacrifice", "quietMove")
    await keyed(db, "exact", 1600, (), material="QvQ", lichess=(*both, "short"))
    await keyed(db, "more", 1500, (), material="QvQ", lichess=(*both, "deflection"))
    await keyed(db, "same", 1510, (), lichess=("sacrifice",))
    await keyed(db, "other", 1500, (), lichess=("quietMove",))
    await keyed(db, "phase", 1500, (), lichess=both, phase="middlegame")

    found = await ids(db, user_id, seed, motif="sacrifice", motifs=frozenset(both))

    # Exact motif set 2, same material 1, then the rating distance.
    assert found == ["exact", "same", "more"]
