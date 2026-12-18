"""Plan terms on hand-built boards. Both sides must read the same on a mirrored board."""

import chess
import pytest

from premove_chess import plan_terms as pt

START = chess.Board()
ITALIAN = chess.Board("r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4")


def test_start_position() -> None:
    assert pt.terms(START, chess.WHITE) == {
        "undeveloped": 4,
        "centre_pawns": 0,
        "centre_control": 0 + 0 + 0 + 0,
        "space": 8,
        "shelter": 3,
        "king_files": 0,
        "castling": 2,
    }


def test_development_counts_only_first_squares_of_the_kind() -> None:
    assert pt.undeveloped(ITALIAN, chess.WHITE) == 2  # Nb1 and Bc1
    assert pt.undeveloped(ITALIAN, chess.BLACK) == 2  # Ng8 and Bc8
    # A knight on f1 went back, but f1 is a bishop's square.
    assert pt.undeveloped(chess.Board("4k3/8/8/8/8/8/8/4KN2 w - - 0 1"), chess.WHITE) == 0


def test_centre() -> None:
    assert pt.centre_pawns(ITALIAN, chess.WHITE) == 1
    # Nf3 hits d4 and e5, Bc4 hits d5, the e4 pawn hits d5.
    assert pt.centre_control(ITALIAN, chess.WHITE) == 4


def test_space_drops_squares_an_enemy_pawn_attacks() -> None:
    board = chess.Board("4k3/8/8/4p3/8/8/8/4K3 w - - 0 1")
    assert pt.space(board, chess.WHITE) == 10  # d4 and f4 are hit
    assert pt.space(board, chess.BLACK) == 11  # the pawn stands on e5


@pytest.mark.parametrize(
    ("fen", "shelter", "files"),
    [
        ("6k1/8/8/8/8/8/5PPP/6K1 w - - 0 1", 3, 0),
        ("6k1/8/8/8/6P1/7P/5P2/6K1 w - - 0 1", 2, 0),
        ("6k1/8/8/8/8/8/5P2/6K1 w - - 0 1", 1, 2),
        ("6k1/8/8/8/8/8/PP6/K7 w - - 0 1", 2, 0),
    ],
)
def test_king_shelter(fen: str, shelter: int, files: int) -> None:
    board = chess.Board(fen)
    assert pt.shelter(board, chess.WHITE) == shelter
    assert pt.king_files(board, chess.WHITE) == files


def test_castling_counts_rights() -> None:
    board = chess.Board("r3k2r/8/8/8/8/8/8/R3K2R w Kq - 0 1")
    assert pt.castling(board, chess.WHITE) == 1
    assert pt.castling(board, chess.BLACK) == 1


@pytest.mark.parametrize("board", [START, ITALIAN])
def test_a_mirrored_board_swaps_the_sides(board: chess.Board) -> None:
    assert pt.terms(board, chess.WHITE) == pt.terms(board.mirror(), chess.BLACK)
    assert pt.terms(board, chess.BLACK) == pt.terms(board.mirror(), chess.WHITE)
