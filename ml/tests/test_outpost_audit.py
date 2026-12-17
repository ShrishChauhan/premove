"""G6 outpost audit sampling: mistakes where an outpost was on offer, one per game."""

from premove_ml.outpost_audit import Row, can_take_outpost, candidates, in_band

# White to move. Nf4-d5 takes an outpost. h2-h3 does not.
KNIGHTS = "3q2k1/pp3ppp/3p4/8/1N2PN2/8/PP3PPP/3Q2K1 w - - 0 1"
START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def row(game: str, fen: str, uci: str, before: int, after: int) -> Row:
    return (game, 20, fen, uci, before, None, after, None, 1500)


def test_an_outpost_on_offer_is_found() -> None:
    assert can_take_outpost(KNIGHTS, "h2h3")


def test_no_outpost_on_offer_in_the_start_position() -> None:
    assert not can_take_outpost(START, "e2e4")


def test_the_played_move_itself_does_not_count() -> None:
    # Both knights can reach d5, so playing one jump leaves no other move onto an outpost.
    assert not can_take_outpost(KNIGHTS, "f4d5")


def test_candidates_keep_mistakes_with_an_outpost_once_per_game() -> None:
    rows = [
        row("a", KNIGHTS, "h2h3", 300, -300),  # Mistake, outpost on offer.
        row("a", KNIGHTS, "g2g3", 300, -300),  # Same game.
        row("b", KNIGHTS, "h2h3", 30, 20),  # Small drop.
        row("c", START, "e2e4", 300, -300),  # No outpost on offer.
        row("d", KNIGHTS, "h2h3", 300, -300),
    ]

    kept = candidates(rows, seed=1)

    assert sorted(r[0] for r in kept) == ["a", "d"]


def test_in_band_keeps_drops_from_min_to_under_max() -> None:
    assert in_band(5.0, 5, 10)
    assert in_band(9.9, 5, 10)
    assert not in_band(10.0, 5, 10)
    assert not in_band(4.9, 5, 10)
    assert in_band(40.0, 10, None)


def test_candidates_read_an_inaccuracy_band() -> None:
    rows = [
        row("a", KNIGHTS, "h2h3", 300, -300),  # Mistake, out of the band.
        row("b", KNIGHTS, "h2h3", 100, 0),  # About 9 points: an inaccuracy.
    ]

    kept = candidates(rows, seed=1, min_drop=5, max_drop=10)

    assert [r[0] for r in kept] == ["b"]
