"""c9 PR B facts: weak pawns, the worst piece and the opponent's idea."""

import chess
import pytest

from premove_chess.pawn_contrast import PawnWeakness
from premove_chess.positional_hints import (
    WorstPiece,
    opponent_idea,
    safe_squares,
    weak_pawns,
    worst_piece,
)
from premove_chess.types import Cp, Mate

# Black's d5 and White's a2 are isolated. White's e3 keeps d5 from being passed.
BOTH_WEAK = "4k3/pp3ppp/8/3p4/8/4P3/P4PPP/4K3 w - - 0 1"
# Black's d4 is isolated but passed, and White has no pawns.
PASSED = "4k3/8/8/8/3p4/8/8/4K3 w - - 0 1"
# Four isolated pawns a side, none passed.
FOUR = "4k3/p1p1p1p1/8/8/8/8/P1P1P1P1/4K3 w - - 0 1"
# The a1 bishop is shut in by b2. The f3 knight is free.
BISHOP_SHUT = "4k3/8/8/8/8/5N2/1P6/B3K3 w - - 0 1"
# The a1 bishop and the h1 knight are both shut in by their own pawns.
TIE = "4k3/8/8/8/8/6P1/1P3P2/B3K2N w - - 0 1"
# The h1 knight's squares f2 and g3 are hit by Black pawns, and nothing guards them.
LOST = "4k3/8/8/8/5p2/4p3/8/K6N w - - 0 1"
# As LOST with a Black queen on g3. Nxg3 loses the knight to fxg3 but wins the queen.
PAYS = "4k3/8/8/8/5p2/4p1q1/8/K6N w - - 0 1"
# Only kings and a pawn.
NO_PIECES = "4k3/8/8/8/8/8/P7/4K3 w - - 0 1"
# White to move. If White passes, Black mates with Rd1.
BACK_RANK = "3r2k1/5ppp/8/8/8/8/5PPP/6K1 w - - 0 1"
# Black to move. If Black passes, White mates with Rd8.
BACK_RANK_BLACK = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 b - - 0 1"
# White is in check from the a1 rook.
IN_CHECK = "6k1/5ppp/8/8/8/8/5PPP/r5K1 w - - 0 1"


def test_weak_pawns_name_the_opponents_first() -> None:
    assert weak_pawns(chess.Board(BOTH_WEAK)) == [PawnWeakness("isolated", chess.D5, chess.BLACK)]


def test_weak_pawns_fall_back_to_the_movers_own() -> None:
    board = chess.Board(BOTH_WEAK)
    board.turn = chess.BLACK
    assert weak_pawns(board) == [PawnWeakness("isolated", chess.A2, chess.WHITE)]
    board.turn = chess.WHITE
    board.remove_piece_at(chess.D5)
    assert weak_pawns(board) == [PawnWeakness("isolated", chess.A2, chess.WHITE)]


def test_weak_pawns_leave_out_passed_pawns() -> None:
    assert weak_pawns(chess.Board(PASSED)) == []


def test_weak_pawns_keep_three_by_square() -> None:
    found = weak_pawns(chess.Board(FOUR))
    assert [w.square for w in found] == [chess.A7, chess.C7, chess.E7]


def test_a_square_both_isolated_and_doubled_shows_once() -> None:
    board = chess.Board("4k3/2p5/2p5/8/8/4P3/3P4/4K3 w - - 0 1")
    assert weak_pawns(board) == [
        PawnWeakness("isolated", chess.C6, chess.BLACK),
        PawnWeakness("isolated", chess.C7, chess.BLACK),
    ]


def test_safe_squares_drop_squares_that_lose_the_piece() -> None:
    assert safe_squares(chess.Board(LOST), chess.H1) == []


def test_a_capture_that_pays_is_safe() -> None:
    assert safe_squares(chess.Board(PAYS), chess.H1) == [chess.G3]


def test_worst_piece_is_the_shut_in_bishop() -> None:
    assert worst_piece(chess.Board(BISHOP_SHUT)) == WorstPiece(chess.A1, chess.BISHOP, 0)


def test_worst_piece_ties_go_to_the_knight() -> None:
    assert worst_piece(chess.Board(TIE)) == WorstPiece(chess.H1, chess.KNIGHT, 0)


def test_no_pieces_means_no_worst_piece() -> None:
    assert worst_piece(chess.Board(NO_PIECES)) is None


def test_opponent_idea_names_a_mate_threat() -> None:
    idea = opponent_idea(BACK_RANK, Cp(0), "d8d1", Mate(-1))
    assert idea is not None
    assert (idea.uci, idea.san) == ("d8d1", "Rd1#")
    assert idea.loss == pytest.approx(50.0)


def test_opponent_idea_reads_win_chance_for_black() -> None:
    idea = opponent_idea(BACK_RANK_BLACK, Cp(0), "d1d8", Mate(1))
    assert idea is not None
    assert (idea.uci, idea.san) == ("d1d8", "Rd8#")
    assert idea.loss == pytest.approx(50.0)


def test_a_small_loss_is_no_idea() -> None:
    assert opponent_idea(BACK_RANK, Cp(0), "d8d1", Cp(-10)) is None


def test_a_loss_of_two_points_or_more_is_an_idea() -> None:
    idea = opponent_idea(BACK_RANK, Cp(0), "d8d1", Cp(-50))
    assert idea is not None
    assert idea.loss == pytest.approx(4.6, abs=0.1)


def test_no_idea_in_check() -> None:
    assert opponent_idea(IN_CHECK, Cp(0), "a1a2", Cp(-500)) is None


def test_an_illegal_null_move_reply_is_no_idea() -> None:
    assert opponent_idea(BACK_RANK, Cp(0), "e2e4", Mate(-1)) is None
