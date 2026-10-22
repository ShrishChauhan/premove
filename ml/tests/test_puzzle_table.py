from collections.abc import Callable
from pathlib import Path

import duckdb

from premove_ml.puzzle_table import COLUMNS, export, main
from premove_ml.puzzles import build


def test_export_has_the_columns_types_and_all_rows(
    puzzle_zst: Callable[..., Path], tmp_path: Path
) -> None:
    src = tmp_path / "puzzles.parquet"
    build(puzzle_zst(n=12), src)
    out = tmp_path / "puzzle_table.parquet"
    assert export(src, out) == 12

    con = duckdb.connect()
    types = con.execute(
        f"SELECT column_name, column_type FROM (DESCRIBE '{out.as_posix()}')"
    ).fetchall()
    assert dict(types) == COLUMNS
    assert list(dict(types)) == list(COLUMNS)
    query = f"SELECT puzzle_id, themes, opening_tags FROM '{out.as_posix()}'"
    rows = {pid: (themes, tags) for pid, themes, tags in con.execute(query).fetchall()}
    assert len(rows) == 12
    assert rows["t00001"][0] == ["fork", "middlegame"]
    assert rows["t00001"][1] == ["Italian_Game", "Italian_Game_Classical_Variation"]
    assert rows["t00000"][1] == []  # no opening tags gives an empty list
    assert not out.with_name(out.name + ".part").exists()


def test_main_writes_the_table_next_to_the_puzzles(
    puzzle_zst: Callable[..., Path], tmp_path: Path
) -> None:
    data = tmp_path / "data"
    build(puzzle_zst(n=5), data / "puzzles" / "puzzles.parquet")
    assert main(["--data-dir", str(data)]) == 0
    assert (data / "puzzles" / "puzzle_table.parquet").exists()


def test_main_fails_without_the_puzzle_file(tmp_path: Path) -> None:
    assert main(["--data-dir", str(tmp_path)]) == 1
