"""c9 PR C two-futures audit, round 2: lines from a fake engine and the row shape."""

from typing import Any, cast

import chess
import chess.engine

from premove_chess.slides import Slide
from premove_ml.slide_audit import Row
from premove_ml.two_futures_audit import line, read

START = "4k3/8/8/8/8/8/8/4K3 w - - 0 1"


class FakeEngine:
    """Best moves in UCI order, an even score at every depth."""

    def analyse(self, board: chess.Board, limit: object, **kw: Any) -> Any:
        moves = sorted(board.legal_moves, key=lambda m: m.uci())
        score = chess.engine.PovScore(chess.engine.Cp(0), chess.WHITE)
        infos = [{"pv": [m], "score": score} for m in moves[: kw.get("multipv", 1)]]
        return infos if "multipv" in kw else infos[0]


ENGINE = cast(chess.engine.SimpleEngine, FakeEngine())


def test_line_extends_one_pv_move_at_a_time_to_six_plies() -> None:
    board = chess.Board(START)
    out = line(ENGINE, board, chess.Move.from_uci("e1f1"))

    assert [m.uci() for m in out] == ["e1f1", "e8d7", "f1e1", "d7c6", "e1d1", "c6b5"]
    assert board.fen() == START


def test_read_skips_the_played_move_as_the_best_future() -> None:
    rows: list[Row] = [("g", 20, START, "e1d1", "w", 1250, 0, None, 0, None)]
    slide = Slide(20, 24, 50, 38, 12, 20, 4.0, START, START, [], [])
    out = read(ENGINE, "g", "1200", slide, rows)

    assert out is not None
    assert (out["played"], out["best"]) == ("Kd1", "Kd2")
    assert (out["plies"], out["reason"], out["gap"]) == (6, "end", 0.0)
    assert out["best_wins"] == [50.0] * 6
    assert (out["best_win"], out["played_win"]) == (50.0, 50.0)
    assert out["best_only"] == out["played_threats"] == []
