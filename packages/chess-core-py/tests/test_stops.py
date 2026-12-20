"""Tests for moves that stop a quiet plan."""

import chess

from premove_chess.stops import Search, stopped

PAWNS = "4k3/1p6/8/8/8/8/P1N5/4K3 w - - 0 1"
"""Black wants b5. After a4 the pawn on b5 would be lost."""


def engine(wish: str, costs: float, answer: str = "a4b5") -> Search:
    def run(board: chess.Board) -> tuple[float, list[str]]:
        if board.turn == chess.BLACK and board.piece_at(chess.A2) and board.piece_at(chess.C2):
            return 50.0, [wish]
        return (50.0 + costs, [answer]) if board.piece_at(chess.B5) else (50.0, [])

    return run


def test_a_pawn_move_that_guards_the_wanted_square_stops_it() -> None:
    board = chess.Board(PAWNS)
    good = engine("b7b5", 20.0)
    assert stopped(board, board.parse_san("a4"), [good, good]) == "b5"


def test_every_depth_must_agree_that_the_move_costs() -> None:
    board = chess.Board(PAWNS)
    move = board.parse_san("a4")
    assert stopped(board, move, [engine("b7b5", 20.0), engine("b7b5", 1.0)]) is None
    assert stopped(board, move, []) is None


def test_another_move_stops_nothing() -> None:
    board = chess.Board(PAWNS)
    good = engine("b7b5", 20.0)
    assert stopped(board, board.parse_san("a3"), [good]) is None
    assert stopped(board, board.parse_san("a4"), [engine("e8d7", 20.0)]) is None


def test_the_answer_must_take_the_man() -> None:
    board = chess.Board(PAWNS)
    elsewhere = engine("b7b5", 20.0, "c2d4")
    assert stopped(board, board.parse_san("a4"), [elsewhere]) is None
