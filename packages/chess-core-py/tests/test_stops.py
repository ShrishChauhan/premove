"""Tests for moves that stop a quiet plan."""

import chess

from premove_chess.stops import Search, denied, stopped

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


BISHOP = "4k3/3b4/8/8/8/5N2/6PP/4K3 w - - 0 1"
"""Black's bishop can go to g4 now. After h3 the pawn takes it there."""


def bishop_engine(lost: float = 30.0, spent: float = 0.0, answer: str = "h3g4") -> Search:
    def run(board: chess.Board) -> tuple[float, list[str]]:
        if not board.piece_at(chess.G4):
            return 50.0, ["e8e7"]
        return (50.0 + lost, [answer]) if board.piece_at(chess.H3) else (50.0 + spent, [])

    return run


def test_an_edge_pawn_takes_a_square_from_a_bishop() -> None:
    board = chess.Board(BISHOP)
    h3 = board.parse_san("h3")
    assert stopped(board, h3, [bishop_engine()]) is None
    assert denied(board, h3, [bishop_engine(), bishop_engine()]) == "Bg4"


def test_the_bishop_move_must_be_sound_before_and_lose_the_man_after() -> None:
    board = chess.Board(BISHOP)
    h3 = board.parse_san("h3")
    assert denied(board, h3, []) is None
    assert denied(board, h3, [bishop_engine(), bishop_engine(lost=2.0)]) is None
    assert denied(board, h3, [bishop_engine(spent=8.0)]) is None
    assert denied(board, h3, [bishop_engine(answer="f3d4")]) is None


def test_only_a_one_step_edge_pawn_move_takes_a_square_away() -> None:
    board = chess.Board(BISHOP)
    assert denied(board, board.parse_san("h4"), [bishop_engine()]) is None
    assert denied(board, board.parse_san("Kf2"), [bishop_engine()]) is None
    inner = chess.Board("4k3/3b4/8/8/8/8/6P1/4K3 w - - 0 1")
    assert denied(inner, inner.parse_san("g3"), [bishop_engine()]) is None


def test_the_best_of_two_denied_moves_is_named() -> None:
    board = chess.Board("4k3/3b4/5n2/8/8/8/6PP/4K3 w - - 0 1")

    def run(position: chess.Board) -> tuple[float, list[str]]:
        man = position.piece_type_at(chess.G4)
        if man is None:
            return 50.0, ["e8e7"]
        if position.piece_at(chess.H3):
            return 80.0, ["h3g4"]
        return (48.0 if man == chess.KNIGHT else 52.0), []

    assert denied(board, board.parse_san("h3"), [run]) == "Ng4"
