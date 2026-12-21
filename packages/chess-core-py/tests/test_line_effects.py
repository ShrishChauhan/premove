"""Tests for what an engine line shows a few moves ahead."""

import chess

from premove_chess.line_effects import file_opened_for_rook

LEVER = "4k3/8/4p3/3p4/8/2P5/8/2R1K3 w - - 0 1"


def test_a_pawn_that_leaves_its_file_opens_it_for_the_rook() -> None:
    board = chess.Board(LEVER)
    line = ["e8d7", "c4d5", "e6d5"]
    assert file_opened_for_rook(board, board.parse_san("c4"), line) == chess.C1


def test_a_file_without_a_rook_is_not_named() -> None:
    board = chess.Board(LEVER.replace("2R1K3", "4K2R"))
    line = ["e8d7", "c4d5", "e6d5"]
    assert file_opened_for_rook(board, board.parse_san("c4"), line) is None


def test_the_file_must_open_within_the_first_six_plies() -> None:
    board = chess.Board(LEVER)
    wait = ["e8d7", "e1d2", "d7c7", "d2e2", "c7d7", "e2d2", "d7e7", "c4d5"]
    assert file_opened_for_rook(board, board.parse_san("c4"), wait) is None


def test_a_file_that_was_open_before_is_not_news() -> None:
    board = chess.Board("4k3/8/8/8/8/8/4P3/2R1K3 w - - 0 1")
    assert file_opened_for_rook(board, board.parse_san("e4"), ["e8e7"]) is None
