"""Tests for the engine proof behind "saves" (c16d)."""

import chess

from premove_chess import Cp
from premove_chess.coach_facts import Analysis, facts
from premove_chess.coach_why import really_saved

LOOSE = "4k3/8/8/3r4/8/8/8/3NK3 w - - 0 1"


class Answers:
    """Replies with a line per position, else none. Every score is level."""

    def __init__(self, lines: dict[str, list[str]] | None = None) -> None:
        self.lines = lines or {}

    def analyse(self, fen: str) -> Analysis:
        return Cp(0), self.lines.get(fen, [])


def saved(fen: str, san: str, square: str, oracle: Answers) -> bool:
    board = chess.Board(fen)
    return really_saved(board, board.parse_san(san), chess.parse_square(square), [oracle])


def test_a_loose_man_that_steps_away_is_saved() -> None:
    fen = "4k3/8/8/3r4/5p2/8/8/3N3K w - - 0 1"
    assert saved(fen, "Ne3", "d1", Answers()) is False  # The pawn on f4 takes it there.
    assert saved(fen, "Nc3", "d1", Answers()) is True


def test_a_man_the_engine_wins_back_was_never_lost() -> None:
    board = chess.Board(LOOSE)
    board.push(chess.Move.null())
    board.push_uci("d5d1")
    assert saved(LOOSE, "Nc3", "d1", Answers({board.fen(): ["e1d1"]})) is False


def test_nothing_is_saved_in_check_or_without_an_engine() -> None:
    fen = "4k3/8/8/3r4/8/8/4r3/3NK3 w - - 0 1"
    assert saved(fen, "Kf1", "d1", Answers()) is False
    board = chess.Board(LOOSE)
    assert not really_saved(board, board.parse_san("Nc3"), chess.D1, [])


def test_the_fact_needs_the_proof() -> None:
    fen = LOOSE.replace("3NK3", "3N3K")
    kinds = {f.kind for f in facts(fen, "d1c3", Answers(), held=())}
    assert "saves" in kinds
