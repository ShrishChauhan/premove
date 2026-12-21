"""The check of a claim that a move guards a piece that needed it."""

import chess
import pytest

from premove_ml.coach_claims import _pawn_work

ROOKS = "4k3/8/8/8/1b6/{}/8/R3K3 w - - 0 1"


@pytest.mark.parametrize(
    ("rank", "san", "expected"),
    [("2N5", "Ra3", True), ("2N5", "Rd1", False), ("2R5", "Ra3", False), ("2P5", "Ra3", False)],
)
def test_a_guard_must_reach_a_piece_that_a_guard_helps(rank: str, san: str, expected: bool) -> None:
    board = chess.Board(ROOKS.format(rank))
    move = board.parse_san(san)
    after = board.copy()
    after.push(move)
    assert _pawn_work("support_piece", board, after, move, chess.C3) is expected
