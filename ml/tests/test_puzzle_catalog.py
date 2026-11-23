import csv
import gzip
from pathlib import Path

import duckdb

from premove_ml.puzzle_catalog import COLUMNS, export, main

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

# (puzzle_id, rating_deviation, popularity, nb_plays, themes). Edge values sit on each limit.
ROWS = [
    ("keep1", 80, 90, 500, ["fork", "middlegame"]),
    ("keep2", 60, 100, 9000, []),
    ("wide", 81, 95, 1000, ["fork"]),
    ("unloved", 70, 89, 1000, ["pin"]),
    ("rare", 70, 95, 499, ["mateIn2"]),
]


def write_table(path: Path, rows: list[tuple[str, int, int, int, list[str]]] = ROWS) -> Path:
    """Write a tiny puzzle table with the `premove_ml.puzzle_table` columns."""
    con = duckdb.connect()
    con.execute(
        "CREATE TABLE t (puzzle_id VARCHAR, fen VARCHAR, moves VARCHAR, rating INTEGER,"
        " rating_deviation INTEGER, popularity INTEGER, nb_plays INTEGER, themes VARCHAR[],"
        " opening_tags VARCHAR[])"
    )
    for i, (pid, deviation, popularity, plays, themes) in enumerate(rows):
        con.execute(
            "INSERT INTO t VALUES (?, ?, 'e2e4 e7e5 g1f3', ?, ?, ?, ?, ?, ['Italian_Game'])",
            [pid, START_FEN, 1500 + i, deviation, popularity, plays, themes],
        )
    con.execute(f"COPY t TO '{path.as_posix()}' (FORMAT parquet)")
    return path


def read_catalog(path: Path) -> list[list[str]]:
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def test_export_keeps_rows_inside_the_filter(tmp_path: Path) -> None:
    out = tmp_path / "puzzle_catalog.csv.gz"
    assert export(write_table(tmp_path / "t.parquet"), out) == 2

    header, *rows = read_catalog(out)
    assert header == list(COLUMNS)
    assert {row[0] for row in rows} == {"keep1", "keep2"}
    assert not out.with_name(out.name + ".part").exists()


def test_export_writes_postgres_array_literals(tmp_path: Path) -> None:
    out = tmp_path / "puzzle_catalog.csv.gz"
    export(write_table(tmp_path / "t.parquet"), out)

    rows = {row[0]: row for row in read_catalog(out)[1:]}
    assert rows["keep1"] == [
        "keep1",
        START_FEN,
        "{e2e4,e7e5,g1f3}",
        "1500",
        "80",
        "90",
        "500",
        "{fork,middlegame}",
    ]
    assert rows["keep2"][7] == "{}"  # no themes gives an empty array


def test_export_takes_other_limits(tmp_path: Path) -> None:
    out = tmp_path / "puzzle_catalog.csv.gz"
    table = write_table(tmp_path / "t.parquet")
    assert export(table, out, min_popularity=0, min_plays=0, max_deviation=100) == 5


def test_main_writes_the_catalog_next_to_the_table(tmp_path: Path) -> None:
    puzzles = tmp_path / "data" / "puzzles"
    puzzles.mkdir(parents=True)
    write_table(puzzles / "puzzle_table.parquet")
    assert main(["--data-dir", str(tmp_path / "data")]) == 0
    assert (puzzles / "puzzle_catalog.csv.gz").exists()


def test_main_fails_without_the_table(tmp_path: Path) -> None:
    assert main(["--data-dir", str(tmp_path)]) == 1
