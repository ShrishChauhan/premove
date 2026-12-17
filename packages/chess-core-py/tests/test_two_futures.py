"""Two futures (c9 PR C): stop at a visible gap or a detector difference, report the change."""

import chess
import pytest

from premove_chess.slides import Finding
from premove_chess.two_futures import Future, reveal

KINGS = "4k3/8/8/8/8/8/8/4K3 w - - 0 1"
WEST = ["e1d1", "e8d8", "d1c1", "d8c8", "c1b1", "c8b8"]
EAST = ["e1f1", "e8f8", "f1g1", "f8g8", "g1h1", "g8h8"]
FLAT = [50.0] * 6


def test_stops_at_the_first_visible_gap() -> None:
    out = reveal(KINGS, Future(WEST, [50, 50, 52, 58, 60, 60]), Future(EAST, FLAT))

    assert (out.plies, out.reason, out.gap) == (4, "gap", 8.0)
    assert out.best_fen == "2k5/8/8/8/8/8/8/2K5 w - - 4 3"


def test_runs_to_six_plies_without_a_change() -> None:
    out = reveal(KINGS, Future(WEST, FLAT), Future(EAST, [48.0] * 6))

    assert (out.plies, out.reason, out.gap) == (6, "end", 2.0)
    assert out.best_only == out.played_only == []
    assert out.material == 0


def test_a_gap_for_the_played_line_does_not_stop() -> None:
    out = reveal(KINGS, Future(WEST, FLAT), Future(EAST, [60.0] * 6))

    assert (out.plies, out.reason) == (6, "end")


def test_the_shorter_line_ends_the_reveal() -> None:
    out = reveal(KINGS, Future(WEST[:4], FLAT[:4]), Future(EAST, FLAT))

    assert (out.plies, out.reason) == (4, "end")


def test_a_new_finding_stops_the_reveal() -> None:
    # a2-a4 passes the b4 pawn: both pawns become passed in the best future only.
    fen = "4k3/8/8/8/1p6/8/P7/4K3 w - - 0 1"
    out = reveal(fen, Future(["a2a4", "e8d8"], FLAT[:2]), Future(["e1d1", "e8d8"], FLAT[:2]))

    assert (out.plies, out.reason) == (1, "finding")
    assert Finding("passed", chess.WHITE, chess.A4) in out.best_only
    assert Finding("passed", chess.BLACK, chess.B4) in out.best_only


def test_material_is_the_mover_view_of_best_minus_played() -> None:
    fen = "4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1"
    out = reveal(fen, Future(["e4d5"], [50.0]), Future(["e1d1"], [50.0]))
    assert out.material == 1

    black = "4k3/8/8/3p4/4P3/8/8/4K3 b - - 0 1"
    out = reveal(black, Future(["d5e4"], [50.0]), Future(["e8d8"], [50.0]))
    assert out.material == 1


def test_open_diagonals_alone_do_not_stop() -> None:
    fen = "4k3/8/8/8/8/8/8/2B1K3 w - - 0 1"
    best = ["c1d2", "e8d8", "d2c3", "d8c8", "c3b4", "c8b8"]
    played = ["c1e3", "e8f8", "e3f4", "f8g8", "f4g5", "g8h8"]
    out = reveal(fen, Future(best, FLAT), Future(played, FLAT))

    assert (out.plies, out.reason) == (6, "end")


def test_threats_only_in_one_future_are_listed() -> None:
    fen = "4k2r/8/8/8/8/8/8/4K1N1 w - - 0 1"
    out = reveal(fen, Future(["g1f3"], [50.0]), Future(["g1h3"], [50.0]))

    assert out.best_threats == []
    assert [(t.square, t.piece, t.color) for t in out.played_threats] == [
        (chess.H3, chess.KNIGHT, chess.WHITE)
    ]


def test_moves_and_wins_must_match() -> None:
    with pytest.raises(ValueError):
        reveal(KINGS, Future(WEST, FLAT[:5]), Future(EAST, FLAT))
    with pytest.raises(ValueError):
        reveal(KINGS, Future([], []), Future(EAST, FLAT))
