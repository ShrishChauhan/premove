"""Tests for moves that avoid an even trade."""

import chess
import pytest

from premove_chess.avoided_trades import avoided_trade

QUEENS = "3qk3/8/8/8/8/8/8/3QK3 w - - 0 1"


def test_a_queen_that_leaves_the_line_avoids_the_queen_trade() -> None:
    board = chess.Board(QUEENS)
    assert avoided_trade(board, board.parse_san("Qe2+")) == (chess.D1, chess.D8)


def test_a_queen_that_stays_on_the_line_avoids_nothing() -> None:
    board = chess.Board(QUEENS)
    assert avoided_trade(board, board.parse_san("Qd2")) is None


def test_a_bishop_and_a_knight_are_an_even_trade() -> None:
    board = chess.Board("4k3/8/8/6n1/4B3/5P2/8/4K3 w - - 0 1")
    assert avoided_trade(board, board.parse_san("Bb7")) == (chess.E4, chess.G5)


@pytest.mark.parametrize(
    ("fen", "san"),
    [
        # Nobody guards the bishop, so the knight wins it: that is a rescue, not a trade.
        ("4k3/8/8/6n1/4B3/8/8/4K3 w - - 0 1", "Bb7"),
        # The pawn on d5 wins the bishop for a pawn as well.
        ("4k3/8/8/3p2n1/4B3/5P2/8/4K3 w - - 0 1", "Bc2"),
        # A capture trades or wins something itself.
        ("4k3/1p6/8/6n1/4B3/5P2/8/4K3 w - - 0 1", "Bxb7"),
        # A rook that attacks the bishop would lose the exchange.
        ("4k3/8/8/8/4B2r/5P2/8/4K3 w - - 0 1", "Bb7"),
    ],
)
def test_other_retreats_do_not_count(fen: str, san: str) -> None:
    board = chess.Board(fen)
    assert avoided_trade(board, board.parse_san(san)) is None


def test_a_pinned_enemy_piece_threatens_no_trade() -> None:
    board = chess.Board("6k1/6n1/8/6B1/5n2/5P2/6P1/4K1R1 w - - 0 1")
    assert avoided_trade(board, board.parse_san("Bh6")) is None
