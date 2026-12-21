"""Tests for captures that double pawns."""

import chess
import pytest

from premove_chess.doubled_pawns import accepts_doubled, inflicts_doubled

SPANISH = "r1bqkbnr/1ppp1ppp/p1n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 4"
TAKEN = "r1bqkbnr/1ppp1ppp/p1B5/4p3/4P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 0 4"


def test_a_pawn_that_takes_back_accepts_doubled_pawns() -> None:
    board = chess.Board(TAKEN)
    assert accepts_doubled(board, board.parse_san("dxc6")) == [chess.C7, chess.C6]
    assert accepts_doubled(board, board.parse_san("bxc6")) == [chess.C7, chess.C6]


def test_a_capture_offers_the_other_side_doubled_pawns() -> None:
    board = chess.Board(SPANISH)
    assert inflicts_doubled(board, board.parse_san("Bxc6")) == [chess.C7, chess.C6]


@pytest.mark.parametrize("san", ["O-O", "Ba4"])
def test_a_quiet_move_does_neither(san: str) -> None:
    board = chess.Board(SPANISH)
    move = board.parse_san(san)
    assert accepts_doubled(board, move) == []
    assert inflicts_doubled(board, move) == []


def test_a_pawn_that_leaves_a_doubled_file_for_an_empty_one_accepts_nothing() -> None:
    board = chess.Board("4k3/8/8/3p4/2P5/2P5/8/4K3 w - - 0 1")
    assert accepts_doubled(board, board.parse_san("cxd5")) == []


def test_a_file_that_held_doubled_pawns_already_does_not_count() -> None:
    board = chess.Board("4k3/1pp5/2n5/2p5/B7/8/8/4K3 w - - 0 1")
    capture = board.parse_san("Bxc6+")
    assert inflicts_doubled(board, capture) == []
    board.push(capture)
    assert accepts_doubled(board, board.parse_san("bxc6")) == []


def test_a_pinned_pawn_cannot_take_back() -> None:
    board = chess.Board("3k4/2pp4/2n5/B7/B7/8/8/4K3 w - - 0 1")
    assert inflicts_doubled(board, board.parse_san("Bxc6")) == [chess.C7, chess.C6]
    pinned = chess.Board("3k4/2pp4/2n5/B7/B7/8/8/3RK3 w - - 0 1")
    assert inflicts_doubled(pinned, pinned.parse_san("Bxc6")) == []


def test_a_pawn_that_promotes_on_the_square_doubles_nothing() -> None:
    board = chess.Board("8/1p3pkp/8/8/8/8/p5K1/1n3R2 w - - 0 1")
    assert inflicts_doubled(board, board.parse_san("Rxb1")) == []
