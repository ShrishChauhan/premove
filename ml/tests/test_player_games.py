from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from premove_ml.dump_extract import SCHEMA, game_rows, player_key
from premove_ml.player_games import build, find_shards, main

HEAD = """[Event "Rated Rapid game"]
[Site "https://lichess.org/{gid}"]
[White "{white}"]
[Black "{black}"]
[Result "{result}"]
[UTCDate "2026.10.01"]
[UTCTime "10:00:00"]
[WhiteElo "1500"]
[BlackElo "1600"]
[TimeControl "600+0"]
[Termination "Normal"]

"""
# White: d-pawn takes on e5 at move 3, castles short at move 5. Black drops a pawn.
MOVES = """1. e4 { [%eval 0.2] [%clk 0:10:00] } 1... e5 { [%eval 0.2] [%clk 0:10:00] }
2. d4 { [%eval 0.0] [%clk 0:09:55] } 2... d6 { [%eval 0.5] [%clk 0:09:50] }
3. dxe5 { [%eval 0.5] [%clk 0:09:50] } 3... Nc6 { [%eval 3.0] [%clk 0:09:40] }
4. Nf3 { [%eval 3.0] [%clk 0:09:49] } 4... Bg4 { [%eval 3.0] [%clk 0:09:20] }
5. Be2 { [%eval 3.0] [%clk 0:09:39] } 5... Bxf3 { [%eval 3.0] [%clk 0:08:20] }
6. O-O { [%eval -1.0] [%clk 0:09:37] } 6... Qh4 { [%eval -1.0] [%clk 0:08:10] } """


def _shard(path: Path, games: list[tuple[str, str, str, str]]) -> None:
    rows = []
    for gid, white, black, result in games:
        head = HEAD.format(gid=gid, white=white, black=black, result=result)
        got, reason, _ = game_rows(head + MOVES + result + "\n")
        assert reason is None
        rows += got
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), path)


@pytest.fixture
def dumps(tmp_path: Path) -> Path:
    root = tmp_path / "dumps"
    _shard(
        root / "positions-v2" / "2026-10" / "shard-0000.parquet",
        [("g1", "Ann", "Bob", "1-0"), ("g2", "Cy", "Ann", "1-0")],
    )
    _shard(root / "positions-v2" / "2026-11" / "shard-0000.parquet", [("g3", "Ann", "Dee", "0-1")])
    return root


def test_only_players_with_enough_games_over_all_months_stay(dumps: Path, tmp_path: Path) -> None:
    found = build(find_shards(dumps), tmp_path / "out", min_games=3, memory="300MB")
    assert (found["players_seen"], found["players_kept"], found["rows"]) == (4, 1, 3)
    assert not (tmp_path / "out" / "parts").exists()


def test_measures_match_a_game_counted_by_hand(dumps: Path, tmp_path: Path) -> None:
    build(find_shards(dumps), tmp_path / "out", min_games=1, memory="300MB")
    table = (tmp_path / "out" / "player-games.parquet").as_posix()
    rows = duckdb.sql(f"select * from '{table}' where game_id = 'g1' order by color desc")
    assert rows is not None
    white, black = rows.to_arrow_table().to_pylist()
    assert white["mover_id"] == player_key("Ann")
    assert white["opening"] == "e2e4 e7e5 d2d4 d7d6"
    assert (white["score"], black["score"]) == (1.0, 0.0)
    assert (white["moves"], white["timed"], white["fast"]) == (6, 3, 2)
    assert white["longest"] == pytest.approx(10 / 600)
    assert black["clock_low"] == pytest.approx(490 / 600)
    assert (white["takes"], white["pawn_moves"], white["pawn_far"]) == (1, 3, 1)
    assert (white["castle_ply"], white["castle_long"]) == (11, False)
    assert black["castle_ply"] is None
    # Black moved a bishop to g4 and f3 and the queen to h4: all past the middle.
    assert (black["piece_moves"], black["piece_far"], black["queen_moves"]) == (4, 3, 1)
    # Castling drops White from +3 to -1. Ply 1 has no eval and must not count as winning.
    assert white["loss_opening"] > 30
    assert white["best_w"] == pytest.approx(0.751, abs=0.001)


def test_main_reports_a_missing_dump(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--dumps", str(tmp_path), "--no-mlflow"]) == 1
    assert "no positions-v2 shards" in capsys.readouterr().err
