"""c9 PR A gate: quiet own-game items where a second move sits near the best."""

import pytest

from premove_chess.types import Cp, Line, Mate
from premove_ml.flex_audit import candidates, gaps, near_share
from premove_ml.outpost_audit import Row

# White to move. Quiet middlegame, nothing loose.
QUIET = "3q1rk1/pp3ppp/2pp4/4p3/4P3/2PP1N2/PP4PP/3Q1RK1 w - - 0 1"
# QUIET with the queens off: an ending with few pieces.
ENDING = "5rk1/pp3ppp/2pp4/4p3/4P3/2PP1N2/PP4PP/5RK1 w - - 0 1"
# Black to move in QUIET's structure.
BLACK = "3q1rk1/pp3ppp/2pp4/4p3/4P3/2PP1N2/PP4PP/3Q1RK1 b - - 0 1"


def row(game: str, fen: str, uci: str, before: int, after: int) -> Row:
    return (game, 20, fen, uci, before, None, after, None, 1500)


def test_candidates_keep_quiet_inaccuracies_once_per_game() -> None:
    rows = [
        row("a", QUIET, "h2h3", 100, -20),  # Inaccuracy or worse.
        row("a", QUIET, "h2h3", 100, -20),  # Same game.
        row("b", QUIET, "h2h3", 30, 20),  # Small drop.
        row("c", ENDING, "h2h3", 100, -20),  # Ending.
        row("d", QUIET, "f3e5", 100, -300),  # Drops the knight.
        row("e", QUIET, "h2h3", 100, -20),
    ]

    kept = candidates(rows, seed=1)

    assert sorted(r[0] for r in kept) == ["a", "e"]


def test_gaps_measure_each_line_against_the_best_for_the_mover() -> None:
    lines = [Line("a2a3", Cp(0)), Line("h2h3", Cp(0)), Line("g2g4", Cp(-200))]

    out = gaps(QUIET, lines)

    assert out[0] == pytest.approx(0)
    assert out[1] == pytest.approx(17.6, abs=0.1)


def test_gaps_read_black_from_its_own_side() -> None:
    lines = [Line("a7a6", Cp(-100)), Line("h7h6", Cp(-80))]

    out = gaps(BLACK, lines)

    assert 0 < out[0] < 3


def test_gaps_handle_mates_and_a_single_line() -> None:
    assert gaps(QUIET, [Line("d1d2", Mate(3)), Line("h2h3", Cp(1000))])[0] > 0
    assert gaps(QUIET, [Line("h2h3", Cp(0))]) == []


def test_near_share_counts_items_with_a_second_move_within_the_band() -> None:
    items = [[1.0, 4.0], [2.0], [2.5, 3.0], []]

    assert near_share(items, 2) == pytest.approx(0.5)
    assert near_share(items, 5) == pytest.approx(0.75)
    assert near_share([], 2) == 0
