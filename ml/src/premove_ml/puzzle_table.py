"""Export the puzzle table for the session generator (D4).

Run from the repo root, after `premove_ml.puzzles`:

    uv run --package premove-ml python -m premove_ml.puzzle_table

All puzzles, all splits. FEN and moves keep the Lichess form: the FEN is the position
before the opponent's last move, and the first move is that move. Themes are the Lichess
themes. D4 picks its own filters from the rating and popularity columns.
"""

import argparse
import sys
from pathlib import Path

import duckdb

from premove_ml.paths import DATA_DIR
from premove_ml.puzzles import PuzzleDataError

# Output columns in order, with their DuckDB types.
COLUMNS: dict[str, str] = {
    "puzzle_id": "VARCHAR",
    "fen": "VARCHAR",
    "moves": "VARCHAR",
    "rating": "INTEGER",
    "rating_deviation": "INTEGER",
    "popularity": "INTEGER",
    "nb_plays": "INTEGER",
    "themes": "VARCHAR[]",
    "opening_tags": "VARCHAR[]",
}


def _words(column: str) -> str:
    # An empty or missing field gives an empty list, not [''].
    return f"CASE WHEN coalesce({column}, '') = '' THEN []::VARCHAR[] ELSE string_split({column}, ' ') END"


def export(parquet: Path, out: Path) -> int:
    """Write the puzzle table with one DuckDB COPY.

    Args:
        parquet: The puzzle Parquet from `premove_ml.puzzles`.
        out: Target file. Written to `<out>.part`, then renamed.

    Returns:
        Rows written.

    Raises:
        PuzzleDataError: The written row count differs from the source.
    """
    con = duckdb.connect()
    con.execute("SET enable_progress_bar = false")
    source = "'" + parquet.as_posix().replace("'", "''") + "'"
    part = out.with_name(out.name + ".part")
    select = (
        "SELECT PuzzleId AS puzzle_id, FEN AS fen, Moves AS moves, Rating AS rating,"
        " RatingDeviation AS rating_deviation, Popularity AS popularity, NbPlays AS nb_plays,"
        f" {_words('Themes')} AS themes, {_words('OpeningTags')} AS opening_tags"
        f" FROM {source}"
    )
    con.execute(f"COPY ({select}) TO '{part.as_posix()}' (FORMAT parquet, COMPRESSION zstd)")
    source_rows = con.execute(f"SELECT count(*) FROM {source}").fetchone()
    # The .part suffix hides the file type, so name the reader.
    rows = con.execute(f"SELECT count(*) FROM read_parquet('{part.as_posix()}')").fetchone()
    assert source_rows is not None and rows is not None
    if rows[0] != source_rows[0]:
        part.unlink()
        raise PuzzleDataError(f"Table has {rows[0]} rows, the source has {source_rows[0]}.")
    part.replace(out)
    return int(rows[0])


def main(argv: list[str] | None = None) -> int:
    """Export the table next to the puzzle Parquet.

    Returns:
        0 on success, 1 when the puzzle file is missing or the counts differ.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="data folder")
    args = parser.parse_args(argv)
    parquet = args.data_dir / "puzzles" / "puzzles.parquet"
    if not parquet.exists():
        print(f"error: {parquet} not found. Run premove_ml.puzzles first.", file=sys.stderr)
        return 1
    out = parquet.with_name("puzzle_table.parquet")
    try:
        rows = export(parquet, out)
    except PuzzleDataError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Rows: {rows:,}. Wrote {out}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
