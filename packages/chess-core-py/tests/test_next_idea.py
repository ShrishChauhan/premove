"""Tests for the follow-up of a move."""

import chess
import pytest

from premove_chess.next_idea import Search, next_idea

START = chess.Board()
G3 = chess.Move.from_uci("g2g3")
BG2 = chess.Move.from_uci("f1g2")
E4 = chess.Move.from_uci("e2e4")


def search(free: float, after: float, best: chess.Move, now: float = 50.0) -> Search:
    """A fake engine. The free position has White to move after the move was played."""

    def run(board: chess.Board) -> tuple[float, chess.Move | None]:
        if board.turn == chess.WHITE:
            return free, best
        played_first = board.piece_at(chess.G3) is not None
        return (after if played_first else now), None

    return run


def test_a_free_move_that_gains_enough_is_a_threat() -> None:
    idea = next_idea(START, G3, [search(60, 50, BG2)])
    assert idea is not None
    assert (idea.kind, idea.san, idea.gain) == ("threatens", "Bg2", 10)


def test_a_move_that_became_possible_is_prepared() -> None:
    idea = next_idea(START, G3, [search(52, 50, BG2)])
    assert idea is not None
    assert (idea.kind, idea.san) == ("prepares", "Bg2")


@pytest.mark.parametrize(("now", "kind"), [(51.0, None), (45.0, "prepares")])
def test_a_move_that_was_possible_must_become_better(now: float, kind: str | None) -> None:
    idea = next_idea(START, G3, [search(52, 50, E4, now)])
    assert (idea.kind if idea else None) == kind


def test_the_depths_must_agree_and_the_lowest_gain_counts() -> None:
    assert next_idea(START, G3, [search(60, 50, BG2), search(60, 50, E4)]) is None
    idea = next_idea(START, G3, [search(60, 50, BG2), search(53, 50, BG2)])
    assert idea is not None
    assert (idea.kind, idea.gain) == ("prepares", 3)


def test_no_idea_after_a_check_or_mate_or_without_a_search() -> None:
    board = chess.Board("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1")
    assert next_idea(board, chess.Move.from_uci("a1a8"), [search(99, 50, BG2)]) is None
    assert next_idea(START, G3, []) is None
