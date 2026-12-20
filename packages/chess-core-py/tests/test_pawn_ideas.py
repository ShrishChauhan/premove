"""Tests for passed pawns and pawn contacts."""

import chess
import pytest

from premove_chess.pawn_ideas import advances_passer, contacts, new_passers, passed_pawns


@pytest.mark.parametrize(
    ("fen", "expected"),
    [
        ("4k3/8/8/3P4/8/8/8/4K3 w - - 0 1", {"d5"}),
        ("4k3/2p5/8/3P4/8/8/8/4K3 w - - 0 1", set()),
        ("4k3/3p4/8/3P4/8/8/8/4K3 w - - 0 1", set()),
        ("4k3/8/8/2pP4/8/8/8/4K3 w - - 0 1", {"d5"}),
        ("4k3/8/3P4/3P4/8/8/8/4K3 w - - 0 1", {"d6"}),
    ],
)
def test_passed_pawns(fen: str, expected: set[str]) -> None:
    found = passed_pawns(chess.Board(fen), chess.WHITE)
    assert {chess.square_name(s) for s in found} == expected


def test_black_pawns_run_down_the_board() -> None:
    board = chess.Board("4k3/8/8/8/3p4/8/2P5/4K3 w - - 0 1")
    assert passed_pawns(board, chess.BLACK) == set()
    assert passed_pawns(chess.Board("4k3/2P5/8/8/3p4/8/8/4K3 w - - 0 1"), chess.BLACK) == {chess.D4}


TAKES = "4k3/8/2p5/3P4/8/8/8/4K3 w - - 0 1"


def test_a_new_passer_must_stand_in_every_line() -> None:
    board = chess.Board(TAKES)
    move = board.parse_san("dxc6")
    keeps, loses = ["e8d8", "e1d2"], ["e8d8", "e1d2", "d8c7", "d2c3"]
    assert new_passers(board, move, [keeps, loses]) == [chess.C6]
    guarded = chess.Board("1n2k3/8/2p5/3P4/8/8/8/4K3 w - - 0 1")
    assert new_passers(guarded, move, [["b8c6"], keeps]) == []
    assert new_passers(board, move, [keeps, []]) == []
    assert new_passers(board, move, []) == []


def test_a_passer_that_moves_is_not_new() -> None:
    board = chess.Board("4k3/8/8/3P4/8/8/8/4K3 w - - 0 1")
    move = board.parse_san("d6")
    assert new_passers(board, move, [["e8d7"]]) == []
    assert advances_passer(board, move)
    assert not advances_passer(board, board.parse_san("Kd2"))


def test_a_quiet_pawn_move_makes_contact() -> None:
    board = chess.Board("4k3/8/4p3/8/3P4/8/8/4K3 w - - 0 1")
    assert contacts(board, board.parse_san("d5")) == [chess.E6]
    assert contacts(board, board.parse_san("Kd2")) == []
