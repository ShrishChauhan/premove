"""Tests for men that cannot be taken."""

from collections.abc import Sequence

import chess

from premove_chess.poison import Search, pinned_taker, poisoned


def fixed(answers: dict[str, tuple[float, Sequence[str]]]) -> Search:
    """An engine that knows some positions by the last placement part of the FEN."""

    def run(board: chess.Board) -> tuple[float, Sequence[str]]:
        return answers.get(board.board_fen(), (50.0, []))

    return run


def placed(fen: str, *moves: str) -> str:
    board = chess.Board(fen)
    for san in moves:
        board.push_san(san)
    return board.board_fen()


TRAP = "5rk1/5p2/7p/8/8/5N2/1B5Q/6K1 w - - 0 1"
"""After Ng5 the h6 pawn can take the knight, but that opens the h-file for Qh8 mate."""


def test_a_capture_the_engine_refutes_is_named_with_the_answer() -> None:
    board = chess.Board(TRAP)
    engine = fixed({placed(TRAP, "Ng5", "hxg5"): (100.0, ["h2h8"])})
    found = poisoned(board, board.parse_san("Ng5"), [engine, engine])
    assert [(p.square, p.capture.uci(), p.answer.uci()) for p in found] == [
        (chess.G5, "h6g5", "h2h8")
    ]


def test_an_answer_that_wins_nothing_is_no_punishment() -> None:
    board = chess.Board(TRAP)
    engine = fixed({placed(TRAP, "Ng5", "hxg5"): (100.0, ["g1f1"])})
    assert poisoned(board, board.parse_san("Ng5"), [engine]) == []


def test_a_sound_capture_or_depths_that_differ_give_nothing() -> None:
    board = chess.Board(TRAP)
    move = board.parse_san("Ng5")
    key = placed(TRAP, "Ng5", "hxg5")
    assert poisoned(board, move, [fixed({})]) == []
    one, two = fixed({key: (100.0, ["h2h3"])}), fixed({key: (100.0, ["h2h8"])})
    assert poisoned(board, move, [one, two]) == []
    assert poisoned(board, move, []) == []


def test_a_pinned_pawn_cannot_take() -> None:
    board = chess.Board("6k1/8/1b6/4q3/8/8/5PP1/6K1 b - - 0 1")
    assert pinned_taker(board, board.parse_san("Qg3")) == [chess.F2]
    assert pinned_taker(board, board.parse_san("Qh2+")) == []
