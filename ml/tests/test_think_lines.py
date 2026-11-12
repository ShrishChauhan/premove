"""Tests for the think-time line search job. A fake engine stands in for Stockfish."""

import json
import shutil
from pathlib import Path
from typing import Any

import chess
import chess.engine
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from premove_chess import Cp, Line, Mate
from premove_chess.win_chance import mover_drop, win_chance
from premove_ml import think_lines
from premove_ml.features import position_features
from premove_ml.think_lines import (
    ENGINE_JS,
    engine_lines,
    open_engine,
    row_features,
    run,
    sample,
)

GAMES = {
    "g1": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "O-O"],
    "g2": ["d4", "d5", "c4", "dxc4", "e3", "b5"],
    "g3": ["e4", "d5", "exd5", "Qxd5", "Nc3", "Qa5"],
}
SPLITS = {"g1": "train", "g2": "train", "g3": "test"}


def info(move: str, score: chess.engine.Score, turn: chess.Color, rank: int) -> dict[str, Any]:
    """One python-chess info dict, as `analyse` returns per MultiPV line."""
    return {
        "multipv": rank,
        "pv": [chess.Move.from_uci(move)],
        "score": chess.engine.PovScore(score, turn),
    }


class FakeEngine:
    """Returns the first two legal moves in UCI order. The first is 60 cp better."""

    def __init__(self) -> None:
        self.calls = 0
        self.closed = False

    def analyse(self, board: chess.Board, limit: Any, multipv: int, game: Any) -> list[Any]:
        self.calls += 1
        moves = sorted(board.legal_moves, key=lambda m: m.uci())[:multipv]
        return [
            info(m.uci(), chess.engine.Cp(30 - 60 * i), board.turn, i + 1)
            for i, m in enumerate(moves)
        ]

    def quit(self) -> None:
        self.closed = True


def write_dump(folder: Path) -> Path:
    """A tiny dump shard with the columns the sampler reads. Plies start at 1."""
    rows: list[dict[str, Any]] = []
    for game_id, sans in GAMES.items():
        board = chess.Board()
        for ply, san in enumerate(sans, start=1):
            move = board.parse_san(san)
            rows.append(
                {
                    "game_id": game_id,
                    "split": SPLITS[game_id],
                    "ply": ply,
                    "speed": "rapid",
                    "base_s": 600,
                    "inc_s": 0,
                    "fen_before": board.fen(),
                    "uci": move.uci(),
                    "mover": "w" if board.turn else "b",
                    "mover_elo": 1800,
                    "opp_elo": 1900,
                    "clock_before_s": 600.0 - ply,
                    "clock_after_s": 590.0 - ply,
                    "opp_clock_s": 600.0,
                    "think_s": float(ply),
                    "eval_before_cp": 20,
                    "eval_before_mate": None,
                    "eval_after_cp": 20,
                    "eval_after_mate": None,
                    "pieces": 32,
                    "phase": "opening",
                    "result": "1-0",
                    "termination": "Normal",
                }
            )
            board.push(move)
    folder.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), folder / "shard-0000.parquet")
    return folder


# engine_lines


def test_engine_lines_turns_scores_to_white_view() -> None:
    board = chess.Board("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1")
    infos = [
        info("g8h6", chess.engine.Mate(2), chess.BLACK, 2),
        info("e7e5", chess.engine.Cp(50), chess.BLACK, 1),
    ]
    assert engine_lines(infos) == [Line("e7e5", Cp(-50)), Line("g8h6", Mate(-2))]
    assert board.turn == chess.BLACK


def test_engine_lines_skips_lines_without_a_move() -> None:
    infos = [{"multipv": 1, "score": chess.engine.PovScore(chess.engine.Cp(5), chess.WHITE)}]
    assert engine_lines(infos) == []


# row_features


def row(fen: str, prev_fen: str | None = None, prev_uci: str | None = None) -> dict[str, Any]:
    return {"fen_before": fen, "prev_fen": prev_fen, "prev_uci": prev_uci}


def test_one_legal_move_is_forced() -> None:
    fen = "k7/8/1K6/8/8/8/8/7R b - - 0 1"
    out = row_features(row(fen), [Line("a8b8", Cp(0))])
    assert out["legal_moves"] == 1
    assert out["criticality"] == "forced"
    assert out["gap"] is None


def test_big_gap_is_critical() -> None:
    lines = [Line("e2e4", Cp(200)), Line("a2a3", Cp(-100))]
    out = row_features(row(chess.STARTING_FEN), lines)
    assert out["criticality"] == "critical"
    assert out["gap"] == pytest.approx(mover_drop(chess.STARTING_FEN, Cp(200), Cp(-100)))
    assert out["best_win"] == pytest.approx(win_chance(Cp(200), "white"))
    assert out["legal_moves"] == 20


def test_small_gap_is_flexible() -> None:
    lines = [Line("e2e4", Cp(20)), Line("d2d4", Cp(15))]
    assert row_features(row(chess.STARTING_FEN), lines)["criticality"] == "flexible"


def test_check_evasion_with_two_moves_is_obvious() -> None:
    fen = "k7/8/8/8/8/8/8/K6r w - - 0 1"
    lines = [Line("a1b2", Cp(0)), Line("a1a2", Cp(-500))]
    out = row_features(row(fen), lines)
    assert out["legal_moves"] == 2
    assert out["criticality"] == "obvious"


def test_recapture_is_obvious() -> None:
    prev_fen = "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
    fen = "rnbqkbnr/ppp1pppp/8/3P4/8/8/PPPP1PPP/RNBQKBNR b KQkq - 0 2"
    lines = [Line("d8d5", Cp(0)), Line("g8f6", Cp(150))]
    out = row_features(row(fen, prev_fen, "e4d5"), lines)
    assert out["prev_capture"] == 1
    assert out["criticality"] == "obvious"


def test_best_win_is_from_the_mover_view() -> None:
    fen = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
    out = row_features(row(fen), [Line("e7e5", Cp(-1000)), Line("a7a6", Cp(-990))])
    assert out["best_win"] > 90


def test_row_features_include_position_features() -> None:
    out = row_features(row(chess.STARTING_FEN), [Line("e2e4", Cp(20)), Line("d2d4", Cp(15))])
    for key, value in position_features(chess.STARTING_FEN).items():
        assert out[key] == value


# sample


def test_sample_drops_first_moves_and_joins_the_previous_move(tmp_path: Path) -> None:
    dump = write_dump(tmp_path / "dump")
    table = sample(dump, "train", 100)
    rows = table.to_pylist()
    assert len(rows) == 7 - 2 + 6 - 2
    assert min(r["ply"] for r in rows) == 3
    assert {r["split"] for r in rows} == {"train"}
    source = pq.read_table(dump / "shard-0000.parquet").to_pylist()
    by_key = {(r["game_id"], r["ply"]): r for r in source}
    for r in rows:
        prev = by_key[(r["game_id"], r["ply"] - 1)]
        assert (r["prev_fen"], r["prev_uci"]) == (prev["fen_before"], prev["uci"])
    for column in think_lines.DROPPED_COLUMNS:
        assert column not in table.column_names


def test_sample_is_stable_and_takes_the_limit(tmp_path: Path) -> None:
    dump = write_dump(tmp_path / "dump")
    first = sample(dump, "train", 4).to_pylist()
    assert len(first) == 4
    assert sample(dump, "train", 4).to_pylist() == first
    assert sample(dump, "train", 100).to_pylist()[:4] == first


# run


def test_run_writes_shards_and_resumes(tmp_path: Path) -> None:
    dump = write_dump(tmp_path / "dump")
    engines: list[FakeEngine] = []

    def factory() -> FakeEngine:
        engines.append(FakeEngine())
        return engines[-1]

    sizes = {"train": 5, "validation": 3, "test": 2}
    out = tmp_path / "out"
    code = run(
        dump, out, sizes, shard_rows=2, workers=2, engine_factory=factory, mlruns_dir=None,
        commit="abc", engine_info={"engine_sha256": "x"},
    )  # fmt: skip
    assert code == 0
    assert all(e.closed for e in engines)
    assert sum(e.calls for e in engines) == 5 + 0 + 2
    assert sorted(p.name for p in (out / "train").glob("*.parquet")) == [
        "shard-0000.parquet",
        "shard-0001.parquet",
        "shard-0002.parquet",
    ]
    table = pq.read_table(out / "train")
    assert table.num_rows == 5
    assert set(think_lines.LINE_COLUMNS) <= set(table.column_names)

    manifest = json.loads((out / "manifest.json").read_text("utf-8"))
    assert manifest["rows"] == {"train": 5, "validation": 0, "test": 2}
    assert manifest["engine_sha256"] == "x"
    assert manifest["nodes"] == think_lines.NODES
    text = (out / "manifest.json").read_text("utf-8") + (out / "progress.json").read_text("utf-8")
    assert "g1" not in text and "rnbq" not in text

    engines.clear()
    again = run(dump, out, sizes, shard_rows=2, workers=2, engine_factory=factory,
                mlruns_dir=None, commit="abc", engine_info={})  # fmt: skip
    assert again == 0
    assert sum(e.calls for e in engines) == 0


def test_run_refuses_changed_sizes(tmp_path: Path) -> None:
    dump = write_dump(tmp_path / "dump")
    out = tmp_path / "out"
    args: dict[str, Any] = {"shard_rows": 2, "workers": 1, "engine_factory": FakeEngine,
                            "mlruns_dir": None, "commit": "abc", "engine_info": {}}  # fmt: skip
    assert run(dump, out, {"train": 2, "validation": 0, "test": 0}, **args) == 0
    assert run(dump, out, {"train": 3, "validation": 0, "test": 0}, **args) == 1


# real engine (skipped without Node or the npm package, as in CI)


@pytest.mark.skipif(
    shutil.which("node") is None or not ENGINE_JS.exists(), reason="needs Node and the engine"
)
def test_real_engine_returns_two_lines() -> None:
    engine = open_engine()
    try:
        infos = engine.analyse(
            chess.Board(),
            chess.engine.Limit(nodes=think_lines.NODES),
            multipv=2,
            game=object(),
        )
    finally:
        engine.quit()
    lines = engine_lines(infos)
    assert len(lines) == 2
    assert lines[0].uci != lines[1].uci
