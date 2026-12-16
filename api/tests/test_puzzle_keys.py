"""The `puzzle_keys` table and its backfill (G7)."""

from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.puzzles.keys import fill, key_batch
from premove_chess.similarity import KEYS_VERSION

pytestmark = pytest.mark.anyio

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
# Black's queen move, then White's knight forks king and rook.
FORK = "r3k3/8/8/1N6/8/8/7q/4K3 b - - 0 1"
PUZZLES = {
    "k0001": (FORK, ["h2h3", "b5c7", "e8e7", "c7a8"]),
    "k0002": (START, ["e2e4", "e7e5"]),
    # The knight cannot reach b8, so the line is illegal.
    "k0003": (FORK, ["h2h3", "b5b8"]),
}


async def insert_puzzles(db: AsyncConnection) -> None:
    for puzzle_id, (fen, moves) in PUZZLES.items():
        await db.execute(
            text(
                "INSERT INTO lichess_puzzles"
                " (puzzle_id, fen, moves, rating, rating_deviation, popularity, nb_plays, themes)"
                " VALUES (:id, :fen, :moves, 1500, 80, 90, 1000, ARRAY['short'])"
            ),
            {"id": puzzle_id, "fen": fen, "moves": moves},
        )


async def keys(db: AsyncConnection) -> dict[str, Any]:
    rows = await db.execute(
        text("SELECT puzzle_id, themes, structures, material, phase, version FROM puzzle_keys")
    )
    return {r.puzzle_id: r for r in rows}


async def test_fill_writes_keys_and_skips_an_illegal_line(db: AsyncConnection) -> None:
    await insert_puzzles(db)
    assert await fill(db, size=2) == (2, 1)

    stored = await keys(db)
    assert set(stored) == {"k0001", "k0002"}
    fork = stored["k0001"]
    assert (fork.themes, fork.structures, fork.material, fork.phase) == (
        ["fork"],
        [],
        "MvQR",
        "endgame",
    )
    assert fork.version == KEYS_VERSION
    assert stored["k0002"].themes == []
    assert stored["k0002"].phase == "opening"


async def test_fill_skips_current_rows_and_redoes_old_ones(
    db: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    await insert_puzzles(db)
    await fill(db, size=10)
    await db.execute(text("UPDATE puzzle_keys SET material = 'v' WHERE puzzle_id = 'k0001'"))
    # Current rows stay. Only the illegal line is tried again.
    assert await fill(db, size=10) == (0, 1)
    assert (await keys(db))["k0001"].material == "v"

    monkeypatch.setattr("premove.puzzles.keys.KEYS_VERSION", KEYS_VERSION + 1)
    assert await fill(db, size=10) == (2, 1)
    stored = await keys(db)
    assert stored["k0001"].material == "MvQR"
    assert stored["k0001"].version == KEYS_VERSION + 1


async def test_a_batch_reports_its_last_id(db: AsyncConnection) -> None:
    await insert_puzzles(db)
    first = await key_batch(db, after="", size=2)
    assert first.last == "k0002"
    second = await key_batch(db, after=first.last, size=2)
    assert (second.last, second.written, second.skipped) == ("k0003", 0, 1)
    assert (await key_batch(db, after="k0003", size=2)).last is None


async def test_keys_go_with_their_puzzle(db: AsyncConnection) -> None:
    await insert_puzzles(db)
    await fill(db, size=10)
    await db.execute(text("DELETE FROM lichess_puzzles WHERE puzzle_id = 'k0001'"))
    assert set(await keys(db)) == {"k0002"}


@pytest.mark.parametrize(
    ("column", "value", "check"),
    [
        ("material", "QRRvK", "ck_puzzle_keys_material_shape"),
        ("phase", "late", "ck_puzzle_keys_phase_known"),
        ("version", 0, "ck_puzzle_keys_version_positive"),
    ],
)
async def test_checks_reject_bad_values(
    db: AsyncConnection, column: str, value: object, check: str
) -> None:
    await insert_puzzles(db)
    row: dict[str, object] = {"material": "v", "phase": "endgame", "version": 1}
    row[column] = value
    with pytest.raises(IntegrityError, match=check):
        await db.execute(
            text(
                "INSERT INTO puzzle_keys (puzzle_id, themes, structures, material, phase, version)"
                " VALUES ('k0001', '{}', '{}', :material, :phase, :version)"
            ),
            row,
        )
