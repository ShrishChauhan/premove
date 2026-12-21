"""Tests for what an engine line shows a few moves ahead."""

import chess

from premove_chess.line_effects import file_opened_for_rook

LEVER = "4k3/8/4p3/3p4/8/2P5/8/2R1K3 w - - 0 1"
C_FILE = 2


def test_a_pawn_that_takes_next_opens_its_file_for_the_rook() -> None:
    board = chess.Board(LEVER)
    line = ["e8d7", "c4d5", "e6d5"]
    assert file_opened_for_rook(board, board.parse_san("c4"), line) == (C_FILE, False)


def test_a_capture_opens_the_file_at_once() -> None:
    board = chess.Board(LEVER.replace("8/2P5", "2P5/8"))
    assert file_opened_for_rook(board, board.parse_san("cxd5"), ["e6d5"]) == (C_FILE, True)


def test_a_pawn_that_takes_back_opens_its_file() -> None:
    board = chess.Board("4k3/8/2n5/8/8/2P5/8/2RQK3 w - - 0 1")
    move = board.parse_san("Qd4")
    assert file_opened_for_rook(board, move, ["c6d4", "c3d4"]) == (C_FILE, False)
    assert file_opened_for_rook(board, move, ["e8e7", "e1f2", "c6d4", "c3d4"]) is None


def test_a_pawn_that_is_taken_opens_its_file() -> None:
    board = chess.Board(LEVER)
    assert file_opened_for_rook(board, board.parse_san("c4"), ["d5c4"]) == (C_FILE, False)


def test_a_move_with_no_part_in_the_opening_is_not_named() -> None:
    board = chess.Board("4k3/8/4p3/3p4/2P5/8/8/2R1K3 w - - 0 1")
    line = ["e8d7", "c4d5", "e6d5"]
    assert file_opened_for_rook(board, board.parse_san("Ke2"), line) is None


def test_a_file_without_a_rook_is_not_named() -> None:
    board = chess.Board(LEVER.replace("2R1K3", "4K2R"))
    line = ["e8d7", "c4d5", "e6d5"]
    assert file_opened_for_rook(board, board.parse_san("c4"), line) is None


def test_a_pawn_that_comes_back_closes_the_file() -> None:
    board = chess.Board("4k3/8/8/2np4/2P5/1P6/8/2R1K3 w - - 0 1")
    move = board.parse_san("cxd5")
    assert file_opened_for_rook(board, move, ["e8d7"]) == (C_FILE, True)
    assert file_opened_for_rook(board, move, ["c5a4", "e1d2", "a4c3"]) == (C_FILE, True)
    assert file_opened_for_rook(board, move, ["c5b3"]) == (C_FILE, True)
    taken = chess.Board("4k3/8/8/3p4/1nP5/1P6/8/2R1K3 w - - 0 1")
    line = ["b4c2", "e1d2", "c2b4", "d2c3", "b4c6", "d5c6"]
    assert file_opened_for_rook(taken, taken.parse_san("cxd5"), line) is None
