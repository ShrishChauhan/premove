"""Tests for outposts, space and rook squares."""

import chess
import pytest

from premove_chess.good_squares import (
    centre_pawn,
    gains_space,
    knight_outpost,
    rook_on_seventh,
    rook_to_half_open,
    stands,
)


@pytest.mark.parametrize(
    ("fen", "san", "expected"),
    [
        ("4k3/pp3ppp/8/8/4P3/2N5/8/4K3 w - - 0 1", "Nd5", True),
        # The c7 pawn can still come to c6.
        ("4k3/ppp2ppp/8/8/4P3/2N5/8/4K3 w - - 0 1", "Nd5", False),
        # No own pawn guards the square.
        ("4k3/pp3ppp/8/8/8/2N5/8/4K3 w - - 0 1", "Nd5", False),
        ("4k3/8/2n5/4p3/8/8/PP3PPP/4K3 b - - 0 1", "Nd4", True),
    ],
)
def test_knight_outpost(fen: str, san: str, expected: bool) -> None:
    board = chess.Board(fen)
    assert knight_outpost(board, board.parse_san(san)) is expected


def test_space_needs_new_squares_in_the_enemy_half() -> None:
    board = chess.Board("4k3/pppppppp/8/8/8/8/PPPPPPPP/4K3 w - - 0 1")
    assert gains_space(board, board.parse_san("a4"))
    assert not gains_space(board, board.parse_san("a3"))
    assert not gains_space(board, board.parse_san("Kd1"))
    # The pawns on a4 and e4 already cover b5 and d5.
    board = chess.Board("4k3/8/8/8/P3P3/8/2P5/4K3 w - - 0 1")
    assert not gains_space(board, board.parse_san("c4"))


def test_rook_on_the_seventh_needs_a_target() -> None:
    cut = chess.Board("4k3/8/8/8/8/8/8/3RK3 w - - 0 1")
    assert rook_on_seventh(cut, cut.parse_san("Rd7"))
    empty = chess.Board("8/8/4k3/8/8/8/8/R3K3 w - - 0 1")
    assert not rook_on_seventh(empty, empty.parse_san("Ra7"))


def test_half_open_file() -> None:
    board = chess.Board("4k3/2p5/8/8/8/8/3P4/R3K3 w - - 0 1")
    assert rook_to_half_open(board, board.parse_san("Rc1"))
    assert not rook_to_half_open(board, board.parse_san("Rb1"))


def test_stands() -> None:
    assert stands(chess.D5, [["e8d8", "d5f6", "g7g6"]])
    assert not stands(chess.D5, [["e8d8", "e1d1"], ["c6d5"]])
    assert not stands(chess.D5, [["e8d8", "d5f6", "g7f6"]])
    assert not stands(chess.D5, [])


def test_centre_pawn() -> None:
    board = chess.Board()
    assert centre_pawn(board, board.parse_san("e4")) == [chess.E4, chess.D5]
    assert centre_pawn(board, board.parse_san("c4")) == [chess.D5]
    assert centre_pawn(board, board.parse_san("a4")) == []
    assert centre_pawn(board, board.parse_san("Nf3")) == []
    late = chess.Board("4k3/pppppppp/8/8/8/8/PPPPPPPP/4K3 w - - 0 1")
    assert centre_pawn(late, late.parse_san("e4")) == []
