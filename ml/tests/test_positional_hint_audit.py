"""c9 PR B audit sampling: quiet mistakes, one per game, and the rung text."""

import chess

from premove_chess.types import Cp, Mate
from premove_ml.outpost_audit import Row
from premove_ml.positional_hint_audit import candidates, ladder, quiet_line

# White to move. Quiet middlegame, nothing loose.
QUIET = "3q1rk1/pp3ppp/2pp4/4p3/4P3/2PP1N2/PP4PP/3Q1RK1 w - - 0 1"
# QUIET with the queens off: an ending with few pieces.
ENDING = "5rk1/pp3ppp/2pp4/4p3/4P3/2PP1N2/PP4PP/5RK1 w - - 0 1"
# White to move. If White passes, Black mates with Rd1. Black's a7 is isolated.
BACK_RANK = "3r2k1/p4ppp/8/8/8/8/P4PPP/2B3K1 w - - 0 1"


def row(game: str, fen: str, uci: str, before: int, after: int) -> Row:
    return (game, 20, fen, uci, before, None, after, None, 1500)


def test_candidates_keep_quiet_mistakes_once_per_game() -> None:
    rows = [
        row("a", QUIET, "h2h3", 300, -300),
        row("a", QUIET, "h2h3", 300, -300),  # Same game.
        row("b", QUIET, "h2h3", 30, 20),  # Small drop.
        row("c", ENDING, "h2h3", 300, -300),  # Ending.
        row("d", QUIET, "h2h3", 300, -300),
    ]

    kept = candidates(rows, seed=1)

    assert sorted(r[0] for r in kept) == ["a", "d"]


def test_a_line_with_a_capture_is_not_quiet() -> None:
    board = chess.Board(QUIET)
    quiet = [chess.Move.from_uci(m) for m in ["h2h3", "h7h6", "f3d2", "f8e8"]]
    loud = [chess.Move.from_uci(m) for m in ["f3e5", "d6e5"]]
    assert quiet_line(board, quiet)
    assert not quiet_line(board, loud)


def test_ladder_names_each_rung() -> None:
    rungs = ladder(chess.Board(BACK_RANK), Cp(0), "d8d1", Mate(-1))
    assert rungs[0] == "Weak pawns: Black's a7 (isolated)"
    assert rungs[1].startswith("Worst piece: bishop on c1")
    assert rungs[2] == "Opponent's idea: Rd1#, loss 50.0 points"


def test_ladder_skips_rungs_with_no_fact() -> None:
    rungs = ladder(chess.Board(QUIET), Cp(0), "h7h6", Cp(0))
    assert rungs[2] == "skipped"
