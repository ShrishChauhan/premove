import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import chess
import chess.engine
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from premove_ml import human_optimal as ho

START = chess.STARTING_FEN
BLACK_TO_MOVE = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"


class FakeEngine:
    """Answers `analyse` from a table of White-view centipawns per move. None means mate."""

    def __init__(self, cp: Mapping[str, int | None]) -> None:
        self.cp = cp
        self.calls: list[list[str] | None] = []

    def _info(self, board: chess.Board, uci: str) -> dict[str, Any]:
        value = self.cp[uci]
        score: chess.engine.Score = (
            chess.engine.Mate(2) if value is None else chess.engine.Cp(value)
        )
        return {
            "pv": [chess.Move.from_uci(uci)],
            "score": chess.engine.PovScore(score, chess.WHITE),
        }

    def analyse(
        self,
        board: chess.Board,
        limit: chess.engine.Limit,
        multipv: int = 1,
        root_moves: Sequence[chess.Move] | None = None,
        **_: Any,
    ) -> list[dict[str, Any]]:
        moves = [m.uci() for m in root_moves] if root_moves else list(self.cp)
        self.calls.append([m.uci() for m in root_moves] if root_moves else None)
        white = board.turn == chess.WHITE
        ranked = sorted(moves, key=lambda m: self._key(m), reverse=white)
        return [self._info(board, m) for m in ranked[:multipv]]

    def _key(self, uci: str) -> int:
        value = self.cp[uci]
        return ho.MATE_CP if value is None else value

    def quit(self) -> None:
        pass


def fake_maia(fen: str, elo_self: int, elo_oppo: int) -> dict[str, float]:
    """Higher ratings put more weight on e2e4. Legal moves only, like Maia-2."""
    board = chess.Board(fen)
    moves = sorted(m.uci() for m in board.legal_moves)
    weights = {m: 1.0 for m in moves}
    for favourite in ("e2e4", "d7d5"):
        if favourite in weights:
            weights[favourite] = elo_self / 100
    total = sum(weights.values())
    return {m: w / total for m, w in weights.items()}


# Bands and Maia top moves


def test_band_of_maps_ratings_to_single_maia_bins() -> None:
    assert ho.band_of(1200) == "1200"
    assert ho.band_of(1299) == "1200"
    assert ho.band_of(1300) is None
    assert ho.band_of(1650) == "1600"
    assert ho.band_of(1199) is None


def test_top_moves_orders_by_probability_then_move() -> None:
    probs = {"g1f3": 0.2, "e2e4": 0.5, "d2d4": 0.2, "a2a3": 0.1}
    assert ho.top_moves(probs, 1) == ["e2e4"]
    assert ho.top_moves(probs, 3) == ["e2e4", "d2d4", "g1f3"]
    assert ho.top_moves(probs, 10) == ["e2e4", "d2d4", "g1f3", "a2a3"]


# Engine scores


def test_score_moves_reads_mover_view_scores() -> None:
    engine = FakeEngine({"e7e5": -50, "d7d5": -40, "a7a6": 60})
    best, best_cp, scores = ho.score_moves(engine, BLACK_TO_MOVE, ["d7d5", "a7a6"], 1000)
    assert best == "e7e5"
    assert best_cp == 50
    assert scores == {"d7d5": 40, "a7a6": -60}
    assert engine.calls == [None, ["d7d5", "a7a6"]]


def test_score_moves_counts_mate_as_a_large_score_and_skips_empty_candidates() -> None:
    engine = FakeEngine({"e2e4": None, "d2d4": 30})
    best, best_cp, scores = ho.score_moves(engine, START, [], 1000)
    assert (best, best_cp, scores) == ("e2e4", ho.MATE_CP - 2, {})
    assert engine.calls == [None]


def test_best_is_never_below_a_candidate() -> None:
    class Noisy(FakeEngine):
        def analyse(self, board: chess.Board, *a: Any, **kw: Any) -> list[dict[str, Any]]:
            infos = super().analyse(board, *a, **kw)
            if kw.get("root_moves") is None:  # The full search misses d2d4.
                return [self._info(board, "e2e4")]
            return infos

    engine = Noisy({"e2e4": 10, "d2d4": 35})
    best, best_cp, scores = ho.score_moves(engine, START, ["d2d4"], 1000)
    assert (best, best_cp) == ("d2d4", 35)
    assert scores == {"d2d4": 35}


# Human-optimal rule


def test_human_optimal_needs_a_top_move_within_the_margin_other_than_the_played_one() -> None:
    scores = {"a": 100, "b": 50, "c": 49}
    assert ho.has_human_optimal(["a"], scores, 100, played="x")
    assert not ho.has_human_optimal(["a"], scores, 100, played="a")
    assert ho.has_human_optimal(["b"], scores, 100, played="x")  # exactly 50 cp counts
    assert not ho.has_human_optimal(["c"], scores, 100, played="x")  # 51 cp does not
    assert not ho.has_human_optimal(["a", "c"], scores, 100, played="x", exclude={"a"})
    assert not ho.has_human_optimal(["z"], scores, 100, played="x")  # unscored move


def test_rates_count_per_band_and_k_with_wilson_bounds() -> None:
    def row(band: str, top: list[str], played: str) -> dict[str, Any]:
        scores = {"best": 0, "ok": -30, "bad": -300}
        keys = {"band": band, "top": top, "scores": scores, "best_cp": 0, "best_uci": "best"}
        return keys | {"played": played}

    rows = [
        row("1200", ["bad", "ok", "best"], "bad"),  # k=1 no, k=3 yes, alt yes
        row("1200", ["bad", "bad", "bad"], "x"),  # never
        row("1600", ["best", "bad", "ok"], "x"),  # k=1 yes, alt only at k=3
        row("1600", ["best", "bad", "bad"], "best"),  # played the only good move
    ]
    got = ho.rates(rows, ks=(1, 3))
    assert got["1200"]["1"]["hits"] == 0
    assert got["1200"]["3"] == got["1200"]["3"] | {"n": 2, "hits": 1, "rate": 0.5}
    assert got["1200"]["3"]["alt_hits"] == 1
    assert got["1600"]["1"]["hits"] == 1
    assert got["1600"]["1"]["alt_hits"] == 0
    assert got["1600"]["3"]["alt_hits"] == 1
    low, high = got["1600"]["3"]["ci95"]
    assert 0 < low < 0.5 < high < 1


def test_wilson_bounds() -> None:
    assert ho.wilson(0, 0) == (0.0, 0.0)
    low, high = ho.wilson(50, 100)
    assert low == pytest.approx(0.4038, abs=1e-3)
    assert high == pytest.approx(0.5962, abs=1e-3)


# Spearman and quintiles


def test_spearman_on_monotone_and_tied_data() -> None:
    assert ho.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert ho.spearman([1, 2, 3, 4], [9, 4, 1, 0]) == pytest.approx(-1.0)
    assert ho.spearman([1, 2, 2, 3], [1, 2, 2, 3]) == pytest.approx(1.0)
    assert ho.spearman([1, 1, 1], [1, 2, 3]) is None
    assert ho.spearman([1], [1]) is None


def test_quintile_rates_rise_with_probability() -> None:
    probs = [i / 100 for i in range(100)]
    found = [i >= 50 for i in range(100)]
    rows = ho.quintile_rates(probs, found)
    assert [r["n"] for r in rows] == [20] * 5
    assert [r["found_rate"] for r in rows] == [0.0, 0.0, 0.5, 1.0, 1.0]


# The run


def _write(path: Path, rows: list[dict[str, Any]]) -> None:
    pq.write_table(pa.Table.from_pylist(rows), path)


@pytest.fixture
def inputs(tmp_path: Path) -> Path:
    folder = tmp_path / "inputs"
    folder.mkdir()
    mistake = {"game_id": "g", "ply": 1, "fen": START, "played": "a2a3", "opp_elo": 1250}
    _write(
        folder / ho.MISTAKES_FILE,
        [
            mistake | {"band": "1200", "mover_elo": 1250},
            mistake | {"game_id": "h", "band": "1600", "mover_elo": 1650, "played": "e2e4"},
        ],
    )
    _write(
        folder / ho.PUZZLES_FILE,
        [
            {"puzzle_id": f"p{i}", "fen": START, "solution": s, "rating": r}
            for i, (s, r) in enumerate([("e2e4", 900), ("g1f3", 1500), ("a2a3", 2100)])
        ],
    )
    attempt = {"game_id": "g", "ply": 1, "fen": START, "opp_elo": 1250}
    _write(
        folder / ho.ATTEMPTS_FILE,
        [
            attempt | {"band": "1200", "mover_elo": 1250, "found": True},
            attempt | {"game_id": "h", "band": "1600", "mover_elo": 1650, "found": False},
        ],
    )
    return folder


def _cp() -> dict[str, int | None]:
    cp: dict[str, int | None] = {m.uci(): -200 for m in chess.Board().legal_moves}
    return cp | {"e2e4": 30, "d2d4": 0, "a2a3": -80}


def test_run_writes_report_rows_and_manifest(inputs: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    report = ho.run(
        inputs=inputs,
        out_dir=out,
        workers=1,
        limit=None,
        commit="c0ffee",
        maia=fake_maia,
        engine_factory=lambda: FakeEngine(_cp()),
        nodes=1000,
        engine_info={"engine": "fake"},
    )
    folder = out / ho.folder_name(None)
    assert json.loads((folder / "report.json").read_text("utf-8")) == report
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    assert manifest["commit"] == "c0ffee"
    assert manifest["counts"] == {"mistakes": 2, "puzzles": 3, "attempts": 2}
    # The 1200 player played a2a3. Maia's top move e2e4 is the engine best.
    assert report["human_optimal"]["1200"]["1"]["hits"] == 1
    # The 1600 player played e2e4, the only move within 50 cp.
    assert report["human_optimal"]["1600"]["5"]["hits"] == 0
    assert set(report["difficulty"]["puzzles"]) == {"1200", "1600"}
    assert report["difficulty"]["puzzles"]["1200"]["all"]["n"] == 3
    assert report["difficulty"]["attempts"]["1200"]["n"] == 1
    for name in ("mistakes.parquet", "puzzles.parquet", "attempts.parquet"):
        assert pq.read_table(folder / name).num_rows > 0
    assert "fen" not in pq.read_table(folder / "mistakes.parquet").column_names


def test_limit_keeps_the_first_rows_per_band(inputs: Path, tmp_path: Path) -> None:
    report = ho.run(
        inputs=inputs,
        out_dir=tmp_path / "out",
        workers=1,
        limit=1,
        commit="c0ffee",
        maia=fake_maia,
        engine_factory=lambda: FakeEngine(_cp()),
        nodes=1000,
        engine_info={},
    )
    assert report["counts"] == {"mistakes": 2, "puzzles": 1, "attempts": 2}
