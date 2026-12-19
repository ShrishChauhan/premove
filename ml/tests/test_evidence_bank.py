"""Tests for the shared engine evidence."""

import json
from pathlib import Path
from typing import Any

import chess
import chess.engine
import pytest

from premove_ml.evidence_bank import MATE, evidence, load_bank, pending

# Black threatens Qxh2 mate. The king cannot escape to f1.
THREAT = "6k1/8/3b4/8/7q/8/4RPPP/5RK1 w - - 0 1"


class FakeEngine:
    """Scores a position by material for White and lists legal moves in a fixed order."""

    def analyse(
        self, board: chess.Board, limit: chess.engine.Limit, *, multipv: int = 0, game: object
    ) -> Any:
        value = sum(
            (1 if p.color else -1) * {1: 100, 2: 300, 3: 300, 4: 500, 5: 900, 6: 0}[p.piece_type]
            for p in board.piece_map().values()
        )
        score = chess.engine.PovScore(chess.engine.Cp(value), chess.WHITE)
        moves = sorted(board.legal_moves, key=lambda m: (not board.is_capture(m), m.uci()))
        infos = [{"score": score, "pv": [m]} for m in moves[: multipv or 1]]
        return infos if multipv else infos[0]


def row_of(fen: str, uci: str) -> dict[str, Any]:
    return evidence(FakeEngine(), chess.Board(fen), chess.Move.from_uci(uci))  # type: ignore[arg-type]


def test_stops_compares_the_move_with_other_good_moves() -> None:
    row = row_of(THREAT, "g2g3")
    assert len(row["good"]) == 5 and len(row["free"]) == 3
    captured = row["stops"]["h4h2"]
    # After g3 the pawn blocks nothing on the h file, so the free move stays legal.
    assert set(captured) >= {"g2g3"} and len(captured) == 4
    assert captured["g2g3"] is not None


def test_a_free_move_that_is_no_longer_legal_has_no_score() -> None:
    row = row_of(THREAT, "h2h3")
    assert row["stops"]["h4h2"]["h2h3"] is None


def test_scores_are_from_the_side_that_moved() -> None:
    fen = "4k3/8/8/8/8/8/8/R3K3 w - - 0 1"
    assert row_of(fen, "a1a2")["played"]["score"] == 500
    black = "r3k3/8/8/8/8/8/8/4K3 b - - 0 1"
    assert row_of(black, "a8a7")["played"]["score"] == 500


def test_mate_and_check_need_no_free_move() -> None:
    mate = row_of("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", "a1a8")
    assert mate["played"] == {"score": MATE, "line": []}
    check = row_of("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1", "e1e2")
    assert check["free"] == [] and check["stops"] == {}


def test_pending_splits_the_moves_once_and_skips_the_done(tmp_path: Path) -> None:
    rows = [{"fen": "a", "move": str(i)} for i in range(20)] * 2
    parts = [pending(rows, [], p, 2) for p in (0, 1)]
    assert sorted(parts[0] + parts[1], key=lambda k: int(k[1])) == [
        ("a", str(i)) for i in range(20)
    ]
    (tmp_path / "part-0.jsonl").write_text(
        json.dumps({"key": ["a", parts[0][0][1]]}) + "\n", encoding="utf-8"
    )
    assert pending(rows, load_bank(tmp_path), 0, 2) == parts[0][1:]


@pytest.mark.parametrize("half", [0, 1])
def test_pending_order_is_fixed(half: int) -> None:
    rows = [{"fen": "a", "move": str(i)} for i in range(9)]
    assert pending(rows, [], half, 2) == pending(rows[::-1], [], half, 2)
