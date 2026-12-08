import datetime
import json
from pathlib import Path
from typing import Any

import chess
import chess.engine
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from premove_chess import Cp, Eval, Mate
from premove_ml import dump_extract
from premove_ml.implicit_attempts import (
    PvLine,
    attempts,
    is_opportunity,
    opportunities,
    run,
    sample_players,
    search_pv,
)

# Hanging knight: Black's knight lands on d4, where White's queen takes it for free.
HANG_PREV = "4k3/8/4n3/8/8/8/8/3QK3 b - - 0 1"
HANG = "4k3/8/8/8/3n4/8/8/3QK3 w - - 0 1"
# Knight fork: Nc7+ hits the king on e8 and the rook on a8.
FORK = "r3k3/8/8/1N6/8/7q/8/4K3 w - - 0 1"
# Pin: Bb5 pins the c6 knight to the king, then d5 takes it.
PIN = "4k3/7p/2n5/3P4/8/8/8/4KB2 w - - 0 1"
# Two themes: Nxc7+ takes a hanging bishop and forks king and rook.
TWO = "r3k3/2b5/8/1N6/8/8/8/4K3 w - - 0 1"


def evals(value: Eval | None) -> dict[str, int | None]:
    if value is None:
        return {"cp": None, "mate": None}
    return (
        {"cp": value.cp, "mate": None}
        if isinstance(value, Cp)
        else {"cp": None, "mate": value.mate}
    )


def row(fen: str, uci: str, before: Eval | None, after: Eval | None) -> dict[str, Any]:
    """One dump row. Evals are from White's view, as in the dump."""
    b, a = evals(before), evals(after)
    return {
        "fen_before": fen,
        "uci": uci,
        "eval_before_cp": b["cp"],
        "eval_before_mate": b["mate"],
        "eval_after_cp": a["cp"],
        "eval_after_mate": a["mate"],
    }


# Black was level, then hung the knight: White's eval jumps to +400.
BLUNDER = row(HANG_PREV, "e6d4", Cp(-50), Cp(400))


def lines(best: tuple[str, ...], best_eval: Eval, second_eval: Eval) -> list[PvLine]:
    return [PvLine(best, best_eval), PvLine(("e1e2",), second_eval)]


def themes(found: list[dict[str, Any]]) -> list[tuple[str, bool]]:
    return sorted((a["theme"], a["found"]) for a in found)


def test_a_mistake_by_the_opponent_is_an_opportunity() -> None:
    assert is_opportunity(BLUNDER)


def test_a_small_drop_is_not_an_opportunity() -> None:
    # +70 cp costs Black about 6 win-chance points, under the 10-point mistake level.
    assert not is_opportunity(row(HANG_PREV, "e6d4", Cp(0), Cp(70)))


def test_no_eval_is_not_an_opportunity() -> None:
    assert not is_opportunity(row(HANG_PREV, "e6d4", None, Cp(400)))


def test_taking_the_hanging_knight_is_found() -> None:
    played = row(HANG, "d1d4", Cp(400), Cp(390))
    got = attempts(played, BLUNDER, lines(("d1d4",), Cp(400), Cp(-50)))
    assert themes(got) == [("hangingPiece", True)]
    assert got[0]["gap"] > 10


def test_playing_elsewhere_is_missed() -> None:
    played = row(HANG, "e1e2", Cp(400), Cp(-50))
    got = attempts(played, BLUNDER, lines(("d1d4",), Cp(400), Cp(-50)))
    assert themes(got) == [("hangingPiece", False)]


def test_a_fork_is_found() -> None:
    played = row(FORK, "b5c7", Cp(400), Cp(410))
    got = attempts(played, BLUNDER, lines(("b5c7", "e8d8", "c7a8"), Cp(400), Cp(0)))
    assert themes(got) == [("fork", True)]


def test_a_pin_is_missed() -> None:
    played = row(PIN, "e1e2", Cp(300), Cp(0))
    got = attempts(played, BLUNDER, lines(("f1b5", "h7h6", "d5c6"), Cp(300), Cp(0)))
    assert themes(got) == [("pin", False)]


def test_two_themes_give_two_rows() -> None:
    played = row(TWO, "b5c7", Cp(500), Cp(500))
    got = attempts(played, BLUNDER, lines(("b5c7", "e8d8", "c7a8"), Cp(500), Cp(0)))
    assert themes(got) == [("fork", True), ("hangingPiece", True)]


def test_a_small_gap_is_not_an_attempt() -> None:
    played = row(HANG, "d1d4", Cp(400), Cp(390))
    assert attempts(played, BLUNDER, lines(("d1d4",), Cp(400), Cp(350))) == []


def test_a_forced_move_is_not_an_attempt() -> None:
    played = row(HANG, "d1d4", Cp(400), Cp(390))
    assert attempts(played, BLUNDER, [PvLine(("d1d4",), Cp(400))]) == []


def test_no_opportunity_means_no_attempt() -> None:
    played = row(HANG, "d1d4", Cp(400), Cp(390))
    calm = row(HANG_PREV, "e6d4", Cp(380), Cp(400))
    assert attempts(played, calm, lines(("d1d4",), Cp(400), Cp(-50))) == []


def test_no_eval_after_means_no_attempt() -> None:
    played = row(HANG, "d1d4", Cp(400), None)
    assert attempts(played, BLUNDER, lines(("d1d4",), Cp(400), Cp(-50))) == []


def test_other_themes_are_left_out() -> None:
    # A mate in one is a theme, but not one of the three H0 themes.
    mate = "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1"
    played = row(mate, "a1a8", Cp(300), Mate(0))
    got = attempts(played, BLUNDER, lines(("a1a8",), Mate(1), Cp(0)))
    assert got == []


class FakeEngine:
    """Answers one search with two lines and their PVs."""

    def analyse(self, board: chess.Board, limit: Any, **kw: Any) -> list[dict[str, Any]]:
        assert kw["multipv"] == 2 and limit.nodes == 10_000
        moves = [chess.Move.from_uci(u) for u in ("b5c7", "e8d8", "c7a8")]
        return [
            {"multipv": 2, "pv": [chess.Move.from_uci("e1e2")], "score": pov(0)},
            {"multipv": 1, "pv": moves, "score": pov(400)},
            {"multipv": 3, "score": pov(10)},
        ]


def pov(cp: int) -> chess.engine.PovScore:
    return chess.engine.PovScore(chess.engine.Cp(cp), chess.WHITE)


def test_search_pv_keeps_order_moves_and_white_evals() -> None:
    got = search_pv(FakeEngine(), FORK)
    assert got == [PvLine(("b5c7", "e8d8", "c7a8"), Cp(400)), PvLine(("e1e2",), Cp(0))]


QUIET: dict[str, Any] = {"mlruns_dir": None, "commit": "test", "engine_info": {}}

# Runner: a synthetic dump with the schema of positions v2.


def game(
    game_id: str, white: str, black: str, elos: tuple[int, int], found: bool
) -> list[dict[str, Any]]:
    """Three plies. Black hangs the knight on ply 2. White takes it on ply 3, or does not."""
    start = datetime.datetime(2026, 10, 1, 12, tzinfo=datetime.UTC)
    plies = [
        ("4k3/4n3/8/8/8/8/8/3QK3 w - - 0 1", "e1f1", None, Cp(-50)),
        (HANG_PREV, "e6d4", Cp(-50), Cp(400)),
        (HANG, "d1d4" if found else "e1e2", Cp(400), Cp(390) if found else Cp(-50)),
    ]
    out = []
    for ply, (fen, uci, before, after) in enumerate(plies, start=1):
        white_moves = ply % 2 == 1
        out.append(
            dict.fromkeys(dump_extract.SCHEMA.names)
            | row(fen, uci, before, after)
            | {
                "game_id": game_id,
                "split": "train",
                "ply": ply,
                "speed": "rapid",
                "mover_elo": elos[0] if white_moves else elos[1],
                "opp_elo": elos[1] if white_moves else elos[0],
                "mover_id": white if white_moves else black,
                "opp_id": black if white_moves else white,
                "played_at": start + datetime.timedelta(hours=ply),
                "phase": "middlegame",
                "think_s": 3.0,
            }
        )
    return out


def write_dump(folder: Path, rows: list[dict[str, Any]]) -> Path:
    folder.mkdir(parents=True)
    table = pa.Table.from_pylist(rows, schema=dump_extract.SCHEMA)
    pq.write_table(table, folder / "shard-0000.parquet")
    (folder / "manifest.json").write_text("{}", "utf-8")
    return folder


@pytest.fixture
def dump(tmp_path: Path) -> Path:
    rows = []
    for k in range(3):
        rows += game(f"low{k}", "w-low", "b-low", (1200, 1210), found=k != 0)
        rows += game(f"high{k}", "w-high", "b-high", (1800, 1810), found=True)
    rows += game("once", "w-once", "b-once", (1200, 1200), found=True)
    return write_dump(tmp_path / "dump", rows)


class BoardEngine:
    """Knows one position: the hanging knight. Every search gets the same two lines."""

    def __init__(self) -> None:
        self.searches = 0

    def analyse(self, board: chess.Board, limit: Any, **kw: Any) -> list[dict[str, Any]]:
        self.searches += 1
        assert board.fen() == HANG
        return [
            {"multipv": 1, "pv": [chess.Move.from_uci("d1d4")], "score": pov(400)},
            {"multipv": 2, "pv": [chess.Move.from_uci("e1e2")], "score": pov(-50)},
        ]

    def quit(self) -> None:
        pass


def test_sample_players_takes_frequent_players_per_band(dump: Path) -> None:
    got = sample_players(dump, per_band=5, min_games=3).to_pylist()
    assert sorted((p["band"], p["games"]) for p in got) == [("high", 3)] * 2 + [("low", 3)] * 2
    assert all(p["player_id"] != "w-once" for p in got)


def test_sample_players_is_fixed_and_caps_each_band(dump: Path) -> None:
    one = sample_players(dump, per_band=1, min_games=3).to_pylist()
    assert one == sample_players(dump, per_band=1, min_games=3).to_pylist()
    assert sorted(p["band"] for p in one) == ["high", "low"]


def test_run_writes_attempts_and_a_manifest(dump: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    code = run(dump, out, per_band=5, min_games=3, engine_factory=BoardEngine, **QUIET)
    assert code == 0
    table = pq.read_table(out / "shard-0000.parquet").to_pylist()
    white = {r["player_id"] for r in table}
    assert white == {"w-low", "w-high"}
    assert all(r["theme"] == "hangingPiece" and r["ply"] == 3 for r in table)
    manifest = json.loads((out / "manifest.json").read_text("utf-8"))
    assert manifest["players"] == {"high": 2, "low": 2}
    assert manifest["attempts"] == {"high": {"hangingPiece": 3}, "low": {"hangingPiece": 3}}
    assert manifest["found"] == {"high": {"hangingPiece": 3}, "low": {"hangingPiece": 2}}


def test_rerun_searches_nothing_new(dump: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert run(dump, out, per_band=5, min_games=3, engine_factory=BoardEngine, **QUIET) == 0
    engines: list[BoardEngine] = []

    def counting() -> BoardEngine:
        engines.append(BoardEngine())
        return engines[-1]

    assert run(dump, out, per_band=5, min_games=3, engine_factory=counting, **QUIET) == 0
    assert sum(e.searches for e in engines) == 0


def test_a_rerun_with_other_settings_is_refused(dump: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    assert run(dump, out, per_band=5, min_games=3, engine_factory=BoardEngine, **QUIET) == 0
    assert run(dump, out, per_band=4, min_games=3, engine_factory=BoardEngine, **QUIET) == 1


def test_shards_are_read_one_at_a_time_with_the_same_result(dump: Path, tmp_path: Path) -> None:
    rows = pq.read_table(dump / "shard-0000.parquet").to_pylist()
    split = tmp_path / "split"
    split.mkdir()
    # Whole games per shard, as in the dump: the first half of the games, then the rest.
    pq.write_table(
        pa.Table.from_pylist(rows[:9], schema=dump_extract.SCHEMA), split / "shard-0000.parquet"
    )
    pq.write_table(
        pa.Table.from_pylist(rows[9:], schema=dump_extract.SCHEMA), split / "shard-0001.parquet"
    )
    (split / "manifest.json").write_text("{}", "utf-8")
    players = sample_players(dump, per_band=5, min_games=3)
    key = ["game_id", "ply"]
    one = opportunities(dump, players).sort_by([(k, "ascending") for k in key])
    two = opportunities(split, players).sort_by([(k, "ascending") for k in key])
    assert two.num_rows == one.num_rows == 6
    assert two.to_pylist() == one.to_pylist()
