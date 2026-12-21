"""Tests for pawns that gain a guard or an attacker, and for opened diagonals."""

import chess

from premove_chess.pawn_support import (
    opened_diagonals,
    pressed_pawns,
    supported_pawns,
    supported_pieces,
)


def names(squares: list[chess.Square]) -> list[str]:
    return sorted(chess.square_name(s) for s in squares)


def test_a_pawn_attacked_as_often_as_guarded_is_supported() -> None:
    board = chess.Board("rnbqkb1r/pppp1ppp/5n2/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 1")
    assert names(supported_pawns(board, board.parse_san("Nc3"))) == ["e4"]


def test_a_pawn_nobody_attacks_needs_no_support() -> None:
    board = chess.Board()
    assert supported_pawns(board, board.parse_san("Nc3")) == []


def test_a_well_guarded_pawn_needs_no_support() -> None:
    board = chess.Board("rnbqkb1r/pppp1ppp/5n2/4p3/4P3/2NP4/PPP2PPP/R1BQKBNR w KQkq - 0 1")
    assert supported_pawns(board, board.parse_san("Be2")) == []
    assert supported_pawns(board, board.parse_san("Qf3")) == []


def test_a_pinned_guard_does_not_count() -> None:
    board = chess.Board("4k3/8/5n2/b7/4P3/8/8/1N2K3 w - - 0 1")
    assert supported_pawns(board, board.parse_san("Nc3")) == []


def test_a_second_attacker_presses_a_pawn_guarded_once() -> None:
    board = chess.Board("4k3/3p4/4p3/8/8/8/4Q3/R3K3 w - - 0 1")
    assert pressed_pawns(board, board.parse_san("Qf3")) == []
    board = chess.Board("4k3/5p2/4p3/8/8/8/4R3/3QK3 w - - 0 1")
    assert names(pressed_pawns(board, board.parse_san("Qd5"))) == ["e6"]


def test_an_unguarded_pawn_is_pressed_by_one_piece() -> None:
    board = chess.Board("4k3/8/8/p7/8/8/8/4K2R w - - 0 1")
    assert names(pressed_pawns(board, board.parse_san("Rh5"))) == ["a5"]


def test_a_pawn_move_or_a_capture_does_not_press() -> None:
    board = chess.Board("4k3/8/8/p7/8/1P6/8/4K2R w - - 0 1")
    assert pressed_pawns(board, board.parse_san("b4")) == []


def test_e4_opens_two_diagonals() -> None:
    board = chess.Board()
    assert names(opened_diagonals(board, board.parse_san("e4"))) == ["d1", "f1"]
    assert opened_diagonals(board, board.parse_san("a3")) == []


def test_a_rank_or_file_is_not_a_diagonal() -> None:
    board = chess.Board("4k3/8/8/8/8/8/P7/Q3K3 w - - 0 1")
    assert opened_diagonals(board, board.parse_san("a4")) == []
    board = chess.Board("4k3/8/8/8/8/8/N7/Q3K3 w - - 0 1")
    assert opened_diagonals(board, board.parse_san("Nc3")) == []


def test_a_piece_attacked_as_often_as_guarded_is_supported() -> None:
    board = chess.Board("4k3/8/8/8/1b6/2N5/8/R3K3 w - - 0 1")
    assert names(supported_pieces(board, board.parse_san("Ra3"))) == ["c3"]
    assert supported_pieces(board, board.parse_san("Ra2")) == []


def test_a_guard_does_not_help_against_a_cheaper_attacker() -> None:
    board = chess.Board("4k3/8/8/8/1b6/2R5/8/R3K3 w - - 0 1")
    assert supported_pieces(board, board.parse_san("Ra3")) == []


def test_a_piece_nobody_attacks_needs_no_support() -> None:
    board = chess.Board("4k3/8/8/8/8/2N5/8/R3K3 w - - 0 1")
    assert supported_pieces(board, board.parse_san("Ra3")) == []
