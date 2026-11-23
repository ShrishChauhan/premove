import gzip
import shutil
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.puzzles.load import PuzzleLoadError, load, main

pytestmark = pytest.mark.anyio

SAMPLE = Path(__file__).parent / "fixtures" / "puzzles" / "catalog_sample.csv"


async def ids(db: AsyncConnection) -> set[str]:
    result = await db.execute(text("SELECT puzzle_id FROM lichess_puzzles"))
    return set(result.scalars())


def edited(tmp_path: Path, change: tuple[str, str]) -> Path:
    """Copy the sample with one text change."""
    path = tmp_path / "edited.csv"
    original = SAMPLE.read_text(encoding="utf-8")
    assert change[0] in original
    path.write_text(original.replace(change[0], change[1], 1), encoding="utf-8", newline="\n")
    return path


async def test_load_inserts_every_row_with_arrays(db: AsyncConnection) -> None:
    assert await load(db, SAMPLE) == 20

    row = (
        await db.execute(
            text("SELECT moves, rating, themes FROM lichess_puzzles WHERE puzzle_id = 's0000'")
        )
    ).one()
    assert row.moves == ["d2d4", "d7d5", "c2c4", "e7e6"]
    assert row.rating == 800
    assert row.themes == ["fork", "middlegame"]
    empty = await db.execute(text("SELECT themes FROM lichess_puzzles WHERE puzzle_id = 's0002'"))
    assert empty.scalar_one() == []


async def test_load_reads_gzip(db: AsyncConnection, tmp_path: Path) -> None:
    path = tmp_path / "catalog.csv.gz"
    with SAMPLE.open("rb") as src, gzip.open(path, "wb") as dst:
        shutil.copyfileobj(src, dst)

    assert await load(db, path) == 20


async def test_rerun_keeps_the_count(db: AsyncConnection) -> None:
    await load(db, SAMPLE)
    await load(db, SAMPLE)

    count = await db.execute(text("SELECT count(*) FROM lichess_puzzles"))
    assert count.scalar_one() == 20


async def test_rerun_updates_a_changed_row(db: AsyncConnection, tmp_path: Path) -> None:
    await load(db, SAMPLE)
    await load(db, edited(tmp_path, (",800,70,", ",850,70,")))

    rating = await db.execute(text("SELECT rating FROM lichess_puzzles WHERE puzzle_id = 's0000'"))
    assert rating.scalar_one() == 850


async def test_rows_missing_from_a_newer_file_stay(db: AsyncConnection, tmp_path: Path) -> None:
    await load(db, SAMPLE)
    lines = SAMPLE.read_text(encoding="utf-8").splitlines(keepends=True)
    shorter = tmp_path / "shorter.csv"
    shorter.write_text("".join(lines[:6]), encoding="utf-8", newline="\n")

    assert await load(db, shorter) == 5
    assert len(await ids(db)) == 20


async def test_sample_keeps_the_same_rows(db: AsyncConnection) -> None:
    assert await load(db, SAMPLE, sample=7) == 7
    first = await ids(db)
    await db.execute(text("DELETE FROM lichess_puzzles"))

    await load(db, SAMPLE, sample=7)
    assert await ids(db) == first
    assert len(first) == 7


async def test_bad_row_aborts_and_keeps_the_old_rows(db: AsyncConnection, tmp_path: Path) -> None:
    await load(db, SAMPLE)
    bad = edited(tmp_path, (",900,71,", ",nine hundred,71,"))

    with pytest.raises(Exception, match="nine hundred"):
        async with db.begin_nested():
            await load(db, bad)

    rating = await db.execute(text("SELECT rating FROM lichess_puzzles WHERE puzzle_id = 's0001'"))
    assert rating.scalar_one() == 900
    assert len(await ids(db)) == 20


async def test_wrong_header_is_refused(db: AsyncConnection, tmp_path: Path) -> None:
    with pytest.raises(PuzzleLoadError, match="header"):
        await load(db, edited(tmp_path, ("nb_plays", "plays")))


async def test_short_row_is_refused(db: AsyncConnection, tmp_path: Path) -> None:
    with pytest.raises(PuzzleLoadError, match="line 2"):
        await load(db, edited(tmp_path, (',"{fork,middlegame}"', "")))


def test_main_fails_without_the_file(tmp_path: Path) -> None:
    assert main([str(tmp_path / "missing.csv.gz")]) == 1
