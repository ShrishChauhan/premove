"""Tests for the cover of the own king and for a king that steps to the side."""

import chess
import pytest

from premove_chess.king_cover import king_to_side, loosens_cover

CASTLED = "6k1/5ppp/8/8/8/8/PPP2PPP/6K1 w - - 0 1"


@pytest.mark.parametrize(
    ("san", "expected"),
    [("g4", True), ("g3", True), ("h4", True), ("f4", True), ("h3", False), ("b4", False)],
)
def test_which_pawn_moves_leave_the_cover(san: str, expected: bool) -> None:
    board = chess.Board(CASTLED)
    assert loosens_cover(board, board.parse_san(san)) is expected


def test_black_is_read_from_its_own_side() -> None:
    board = chess.Board(CASTLED.replace(" w ", " b "))
    assert loosens_cover(board, board.parse_san("g5"))


def test_a_king_in_the_centre_has_no_cover_to_lose() -> None:
    board = chess.Board()
    assert not loosens_cover(board, board.parse_san("f4"))


def test_a_king_step_to_the_side() -> None:
    board = chess.Board(CASTLED)
    assert king_to_side(board, board.parse_san("Kh1"))
    assert not king_to_side(board, board.parse_san("Kf1"))


def test_castling_or_an_answer_to_a_check_does_not_count() -> None:
    board = chess.Board("4k3/8/8/8/8/8/8/4K2R w K - 0 1")
    assert not king_to_side(board, board.parse_san("O-O"))
    board = chess.Board("4k1r1/8/8/8/8/8/8/6K1 w - - 0 1")
    assert not king_to_side(board, board.parse_san("Kh2"))
