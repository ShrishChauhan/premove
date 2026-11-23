"""Export the filtered puzzle catalog that the API loads into Postgres (D4).

Run from the repo root, after `premove_ml.puzzle_table`:

    uv run --package premove-ml python -m premove_ml.puzzle_catalog

Writes a gzip CSV with a header. Moves and themes are Postgres array literals, so
`COPY` reads them as `text[]`. Opening tags are dropped. The planner does not use them.
"""

import argparse
import sys
from pathlib import Path

import duckdb

from premove_ml.paths import DATA_DIR
from premove_ml.puzzles import PuzzleDataError

# Output columns in order. Same order as the `lichess_puzzles` table.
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


def export(
    table: Path,
    out: Path,
    min_popularity: int = 90,
    min_plays: int = 500,
    max_deviation: int = 80,
) -> int:
    """Write the puzzles inside the filter with one DuckDB COPY.

    Args:
        table: The puzzle table from `premove_ml.puzzle_table`.
        out: Target `.csv.gz` file. Written to `<out>.part`, then renamed.
        min_popularity: Lowest Lichess popularity kept.
        min_plays: Fewest plays kept.
        max_deviation: Highest rating deviation kept.

    Returns:
        Rows written.

    Raises:
        PuzzleDataError: The written row count differs from the filtered source.
    """
    con = duckdb.connect()
    con.execute("SET enable_progress_bar = false")
    source = "read_parquet('" + table.as_posix().replace("'", "''") + "')"
    where = (
        f"WHERE rating_deviation <= {int(max_deviation)} AND popularity >= {int(min_popularity)}"
        f" AND nb_plays >= {int(min_plays)}"
    )
    # Lichess moves are UCI and themes are camelCase words, so neither needs quoting.
    select = (
        "SELECT puzzle_id, fen, '{' || replace(moves, ' ', ',') || '}' AS moves, rating,"
        " rating_deviation, popularity, nb_plays,"
        " '{' || array_to_string(themes, ',') || '}' AS themes"
        f" FROM {source} {where} ORDER BY puzzle_id"
    )
    part = out.with_name(out.name + ".part")
    # The .part suffix hides the file type, so name the compression.
    # COMMENT '' stops DuckDB quoting lines that hold a #.
    con.execute(
        f"COPY ({select}) TO '{part.as_posix()}'"
        " (FORMAT csv, HEADER true, COMMENT '', COMPRESSION gzip)"
    )
    source_rows = con.execute(f"SELECT count(*) FROM {source} {where}").fetchone()
    rows = con.execute(
        f"SELECT count(*) FROM read_csv('{part.as_posix()}', header=true, compression='gzip',"
        " all_varchar=true)"
    ).fetchone()
    assert source_rows is not None and rows is not None
    if rows[0] != source_rows[0]:
        part.unlink()
        raise PuzzleDataError(f"Catalog has {rows[0]} rows, the filter keeps {source_rows[0]}.")
    part.replace(out)
    return int(rows[0])


def main(argv: list[str] | None = None) -> int:
    """Export the catalog next to the puzzle table.

    Returns:
        0 on success, 1 when the table is missing or the counts differ.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="data folder")
    args = parser.parse_args(argv)
    table = args.data_dir / "puzzles" / "puzzle_table.parquet"
    if not table.exists():
        print(f"error: {table} not found. Run premove_ml.puzzle_table first.", file=sys.stderr)
        return 1
    out = table.with_name("puzzle_catalog.csv.gz")
    try:
        rows = export(table, out)
    except PuzzleDataError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Rows: {rows:,}. Wrote {out}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
