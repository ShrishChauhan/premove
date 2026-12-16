"""Fill `puzzle_keys` with the similarity keys of each catalog puzzle (G7).

Run from the repo root after `premove.puzzles.load`:

    uv run --package premove-api python -m premove.puzzles.keys [--batch 2000] [--limit N]

It keys puzzles with no row or an older `KEYS_VERSION`, one batch per transaction. A stopped
run loses one batch at most, and a rerun resumes. One process, about 1 ms per puzzle.
"""

import argparse
import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from premove.db.engine import asyncpg_url
from premove.db.models import PuzzleKeys
from premove.settings import Settings
from premove_chess.similarity import KEYS_VERSION, puzzle_keys

BATCH = 2000

PENDING = text(
    "SELECT p.puzzle_id, p.fen, p.moves FROM lichess_puzzles p"
    " LEFT JOIN puzzle_keys k USING (puzzle_id)"
    " WHERE p.puzzle_id > :after AND (k.puzzle_id IS NULL OR k.version < :version)"
    " ORDER BY p.puzzle_id LIMIT :size"
)


@dataclass(frozen=True)
class Batch:
    """One batch: the last puzzle read (None when none was left), rows written and skipped."""

    last: str | None
    written: int
    skipped: int


async def key_batch(conn: AsyncConnection, after: str, size: int) -> Batch:
    """Key up to `size` pending puzzles after `after`, in id order. An illegal line is skipped."""
    rows = (
        await conn.execute(PENDING, {"after": after, "version": KEYS_VERSION, "size": size})
    ).all()
    values = []
    for row in rows:
        try:
            keys = puzzle_keys(row.fen, row.moves)
        except ValueError:
            continue
        values.append(
            {
                "puzzle_id": row.puzzle_id,
                "themes": list(keys.themes),
                "structures": list(keys.structures),
                "material": keys.material,
                "phase": keys.phase,
                "version": KEYS_VERSION,
            }
        )
    # An insert with no rows would write one default row.
    if values:
        stmt = insert(PuzzleKeys).values(values)
        await conn.execute(
            stmt.on_conflict_do_update(
                index_elements=[PuzzleKeys.puzzle_id],
                set_={c: stmt.excluded[c] for c in values[0] if c != "puzzle_id"},
            )
        )
    last = rows[-1].puzzle_id if rows else None
    return Batch(last, len(values), len(rows) - len(values))


async def _loop(
    run: Callable[[str, int], Awaitable[Batch]], size: int, limit: int | None
) -> tuple[int, int]:
    after, written, skipped = "", 0, 0
    while limit is None or written + skipped < limit:
        batch = await run(after, size if limit is None else min(size, limit - written - skipped))
        if batch.last is None:
            break
        after, written, skipped = batch.last, written + batch.written, skipped + batch.skipped
    return written, skipped


async def fill(
    conn: AsyncConnection, size: int = BATCH, limit: int | None = None
) -> tuple[int, int]:
    """Key every pending puzzle on one connection. Returns rows written and skipped."""
    return await _loop(lambda after, n: key_batch(conn, after, n), size, limit)


async def _run(size: int, limit: int | None) -> int:
    engine = create_async_engine(asyncpg_url(str(Settings().database_url)), poolclass=NullPool)

    async def one(after: str, n: int) -> Batch:
        async with engine.begin() as conn:
            return await key_batch(conn, after, n)

    try:
        written, skipped = await _loop(one, size, limit)
    finally:
        await engine.dispose()
    print(f"Keyed {written:,} puzzles. Skipped {skipped:,} with an illegal line.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Key the pending puzzles in the database named by `DATABASE_URL`."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--batch", type=int, default=BATCH, help="puzzles per transaction")
    parser.add_argument("--limit", type=int, help="stop after this many puzzles")
    args = parser.parse_args(argv)
    return asyncio.run(_run(args.batch, args.limit))


if __name__ == "__main__":
    raise SystemExit(main())
