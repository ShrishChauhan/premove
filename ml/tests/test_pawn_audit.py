"""G6c pawn audit sampling: mistakes that create a pawn weakness, one per game."""

from premove_ml.outpost_audit import Row
from premove_ml.pawn_audit import candidates, weakens

# White to move. c3-c4 leaves d3 backward. h2-h3 weakens nothing.
BACKWARD = "3q1rk1/pp3ppp/2pp4/4p3/4P3/2PP1N2/PP4PP/3Q1RK1 w - - 0 1"
# BACKWARD with the queens off: an ending with few pieces.
ENDING = "5rk1/pp3ppp/2pp4/4p3/4P3/2PP1N2/PP4PP/5RK1 w - - 0 1"


def row(game: str, fen: str, uci: str, before: int, after: int) -> Row:
    return (game, 20, fen, uci, before, None, after, None, 1500)


def test_a_push_that_leaves_a_backward_pawn_weakens() -> None:
    assert weakens(BACKWARD, "c3c4")


def test_a_quiet_move_does_not_weaken() -> None:
    assert not weakens(BACKWARD, "h2h3")


def test_an_ending_does_not_count() -> None:
    assert not weakens(ENDING, "c3c4")


def test_candidates_keep_weakening_mistakes_once_per_game() -> None:
    rows = [
        row("a", BACKWARD, "c3c4", 300, -300),  # Mistake that weakens.
        row("a", BACKWARD, "c3c4", 300, -300),  # Same game.
        row("b", BACKWARD, "c3c4", 30, 20),  # Small drop.
        row("c", BACKWARD, "h2h3", 300, -300),  # Weakens nothing.
        row("d", BACKWARD, "c3c4", 300, -300),
    ]

    kept = candidates(rows, seed=1)

    assert sorted(r[0] for r in kept) == ["a", "d"]


def test_candidates_read_an_inaccuracy_band() -> None:
    rows = [
        row("a", BACKWARD, "c3c4", 300, -300),  # Mistake, out of the band.
        row("b", BACKWARD, "c3c4", 100, 0),  # About 9 points: an inaccuracy.
    ]

    kept = candidates(rows, seed=1, min_drop=5, max_drop=10)

    assert [r[0] for r in kept] == ["b"]
