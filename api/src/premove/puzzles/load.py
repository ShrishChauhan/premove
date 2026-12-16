"""Load the puzzle catalog from `premove_ml.puzzle_catalog` into `lichess_puzzles`.

Run from the repo root:

    uv run --package premove-api python -m premove.puzzles.load <file> [--sample N]

Local dev loads `--sample 50000`. The full load runs once at deploy. Then run
`premove.puzzles.keys` to key the new puzzles.
"""

import argparse
import asyncio
import csv
import gzip
import hashlib
import heapq
import io
import sys
from collections.abc import AsyncIterator, Iterable, Iterator
from pathlib import Path
from typing import TextIO

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import NullPool

from premove.db.engine import asyncpg_url
from premove.settings import Settings

# The catalog header. Same order as the table columns.
COLUMNS = (
    "puzzle_id",
    "fen",
    "moves",
    "rating",
    "rating_deviation",
    "popularity",
    "nb_plays",
    "themes",
)
CHUNK_ROWS = 5000

# Upsert, not truncate: later items rows refer to puzzles, so loaded rows never go away.
UPSERT = text(
    "INSERT INTO lichess_puzzles SELECT * FROM puzzle_load"
    " ON CONFLICT (puzzle_id) DO UPDATE SET"
    " fen = EXCLUDED.fen, moves = EXCLUDED.moves, rating = EXCLUDED.rating,"
    " rating_deviation = EXCLUDED.rating_deviation, popularity = EXCLUDED.popularity,"
    " nb_plays = EXCLUDED.nb_plays, themes = EXCLUDED.themes"
)


class PuzzleLoadError(Exception):
    """The catalog file does not have the expected shape."""


def _open(path: Path) -> TextIO:
    if path.name.endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return path.open(encoding="utf-8", newline="")


def _checked(reader: Iterator[list[str]]) -> Iterator[list[str]]:
    # Line 1 is the header. No field holds a newline, so one row is one line.
    for line, row in enumerate(reader, start=2):
        if len(row) != len(COLUMNS):
            raise PuzzleLoadError(f"line {line}: {len(row)} fields, expected {len(COLUMNS)}")
        yield row


def _rank(row: list[str]) -> bytes:
    # A stable hash of the puzzle ID. The same file always gives the same sample.
    return hashlib.blake2b(row[0].encode(), digest_size=8).digest()


async def _chunks(rows: Iterable[list[str]]) -> AsyncIterator[bytes]:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    for i, row in enumerate(rows, start=1):
        writer.writerow(row)
        if i % CHUNK_ROWS == 0:
            yield buffer.getvalue().encode()
            buffer.seek(0)
            buffer.truncate()
    if buffer.tell():
        yield buffer.getvalue().encode()


async def load(conn: AsyncConnection, path: Path, sample: int | None = None) -> int:
    """Upsert the catalog rows into `lichess_puzzles` with `COPY`.

    Rows go into a temporary table first, then into `lichess_puzzles` in one statement.
    The caller owns the transaction, so a bad row leaves the old rows. Rows missing from
    the file stay in the table.

    Args:
        conn: A connection inside a transaction.
        path: A `.csv` or `.csv.gz` catalog file.
        sample: Load only this many rows, picked by a stable hash of the puzzle ID.

    Returns:
        Rows inserted or updated.

    Raises:
        PuzzleLoadError: The header or a row has the wrong number of fields.
    """
    with _open(path) as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header != list(COLUMNS):
            raise PuzzleLoadError(f"header {header}, expected {list(COLUMNS)}")
        rows: Iterable[list[str]] = _checked(reader)
        if sample is not None:
            rows = heapq.nsmallest(sample, rows, key=_rank)
        await conn.execute(
            text("CREATE TEMP TABLE puzzle_load (LIKE lichess_puzzles) ON COMMIT DROP")
        )
        # COPY needs the asyncpg connection. It runs in the transaction SQLAlchemy began.
        raw = await conn.get_raw_connection()
        await raw.driver_connection.copy_to_table(  # type: ignore[union-attr]
            "puzzle_load", source=_chunks(rows), format="csv"
        )
    result = await conn.execute(UPSERT)
    await conn.execute(text("DROP TABLE puzzle_load"))
    return result.rowcount


async def _run(path: Path, sample: int | None) -> int:
    engine = create_async_engine(asyncpg_url(str(Settings().database_url)), poolclass=NullPool)
    try:
        async with engine.begin() as conn:
            rows = await load(conn, path, sample)
            total = (await conn.execute(text("SELECT count(*) FROM lichess_puzzles"))).scalar_one()
    finally:
        await engine.dispose()
    print(f"Loaded {rows:,} rows. The table holds {total:,}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Load a catalog file into the database named by `DATABASE_URL`.

    Returns:
        0 on success, 1 when the file is missing or the load fails.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path, help="catalog .csv or .csv.gz")
    parser.add_argument("--sample", type=int, help="load only this many rows")
    args = parser.parse_args(argv)
    if not args.path.exists():
        print(
            f"error: {args.path} not found. Run premove_ml.puzzle_catalog first.", file=sys.stderr
        )
        return 1
    try:
        return asyncio.run(_run(args.path, args.sample))
    except (PuzzleLoadError, DBAPIError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
