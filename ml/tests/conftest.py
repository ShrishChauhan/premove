"""Synthetic puzzle files for the tests. No real data enters the repo."""

from collections.abc import Callable
from pathlib import Path

import duckdb
import pytest

HEADER = "PuzzleId,FEN,Moves,Rating,RatingDeviation,Popularity,NbPlays,Themes,GameUrl,OpeningTags,DailyDate"
START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def puzzle_row(i: int) -> str:
    """One synthetic row. Some rows have no opening tags or daily date, like the real file."""
    tags = "" if i % 3 == 0 else "Italian_Game Italian_Game_Classical_Variation"
    url = f"https://lichess.org/abcd{i:04d}#20"
    daily = "1608163200000" if i % 7 == 0 else ""
    return f"t{i:05d},{START_FEN},e2e4 e7e5,{1500 + i},75,90,{100 + i},fork middlegame,{url},{tags},{daily}"


def write_zst(text: str, dest: Path) -> Path:
    """Compress text as-is to a .zst file. Each line passes through unchanged."""
    plain = dest.with_suffix("")
    plain.write_text(text, encoding="utf-8", newline="\n")
    con = duckdb.connect()
    # One VARCHAR column per line. The \x01 delimiter and \x02 quote never occur in the text.
    # COMMENT '' matters: otherwise DuckDB quotes every line with a # (GameUrl has one).
    con.execute(
        f"COPY (SELECT line FROM read_csv('{plain.as_posix()}', header=false, delim='\x01',"
        " quote='\x02', escape='\x02', columns={'line': 'VARCHAR'}, auto_detect=false))"
        f" TO '{dest.as_posix()}' (FORMAT csv, HEADER false, DELIM '\x01', QUOTE '\x02',"
        " COMMENT '', COMPRESSION zstd)"
    )
    plain.unlink()
    return dest


@pytest.fixture
def puzzle_zst(tmp_path: Path) -> Callable[..., Path]:
    """Build a .csv.zst with n rows, an optional header and extra raw lines."""

    def make(
        n: int = 30, header: str = HEADER, extra: tuple[str, ...] = (), name: str = "p.csv.zst"
    ) -> Path:
        lines = [header, *(puzzle_row(i) for i in range(n)), *extra]
        return write_zst("\n".join(lines) + "\n", tmp_path / name)

    return make
