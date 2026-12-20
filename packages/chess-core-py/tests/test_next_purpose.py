"""Tests for what a follow-up does."""

import chess
import pytest

from premove_chess.next_purpose import PURPOSES, clause, next_purpose

START = chess.STARTING_FEN


@pytest.mark.parametrize(
    ("fen", "san", "follow", "expected"),
    [
        (START, "e4", "f1c4", "develops"),
        (START, "Nf3", "e2e4", "centre"),
        # The move is a centre pawn move itself.
        (START, "d4", "e2e4", None),
        (START, "a3", "h2h3", None),
        ("4k3/8/8/8/8/5N2/5PPP/4K2R w K - 0 1", "Nd4", "e1g1", "castles"),
        ("6k1/5ppp/8/8/8/8/7P/R6K w - - 0 1", "h3", "a1a8", "mates"),
        ("4k3/8/8/3P4/8/8/8/4K3 w - - 0 1", "Kd2", "d5d6", "pushes_passer"),
        ("4k3/4p3/5n2/8/8/2N5/8/4K3 w - - 0 1", "Nd5", "d5f6", "trades"),
        ("4k3/8/5n2/8/8/2N5/8/4K3 w - - 0 1", "Nd5", "d5f6", None),
    ],
)
def test_next_purpose(fen: str, san: str, follow: str, expected: str | None) -> None:
    board = chess.Board(fen)
    assert next_purpose(board, board.parse_san(san), chess.Move.from_uci(follow)) == expected


def test_every_purpose_has_words() -> None:
    board, follow = chess.Board(), chess.Move.from_uci("g1f3")
    assert all(clause(board, follow, p).startswith("which ") for p in PURPOSES)
    assert clause(board, follow, "develops") == "which develops the knight"
