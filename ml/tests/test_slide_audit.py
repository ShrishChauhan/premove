"""c8 slide audit sampling: own moves per side in a band, one slide per game."""

from premove_ml.slide_audit import Row, own_moves, pick, sides

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
BLACK = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR b KQkq - 0 1"
# White's eval in cp before each White move: a slide from about 63 to about 47.
SLIDE_CP = [150, 110, 70, 30, -30, -30, -30]


def game(gid: str, cps: list[int], white_elo: int = 1250, black_elo: int = 1650) -> list[Row]:
    """A game with a White move at each even ply from 20, and a quiet Black reply."""
    rows: list[Row] = []
    for i, cp in enumerate(cps):
        nxt = cps[i + 1] if i + 1 < len(cps) else cp
        rows.append((gid, 20 + 2 * i, START, "g1f3", "w", white_elo, cp, None, nxt, None))
        rows.append((gid, 21 + 2 * i, BLACK, "g8f6", "b", black_elo, nxt, None, nxt, None))
    return rows


def test_own_moves_hold_the_mover_win_chance() -> None:
    moves = own_moves([r for r in game("a", SLIDE_CP) if r[4] == "w"])

    assert moves is not None
    assert [m.ply for m in moves] == [20, 22, 24, 26, 28, 30, 32]
    assert moves[0].win > moves[-1].win


def test_a_missing_ply_drops_the_side() -> None:
    rows = [r for r in game("a", SLIDE_CP) if r[4] == "w"]
    assert own_moves(rows[:2] + rows[3:]) is None


def test_an_unscored_move_drops_the_side() -> None:
    rows = [r for r in game("a", SLIDE_CP) if r[4] == "w"]
    rows[2] = (*rows[2][:6], None, None, *rows[2][8:])
    assert own_moves(rows) is None


def test_unscored_opening_moves_are_skipped() -> None:
    rows = [r for r in game("a", SLIDE_CP) if r[4] == "w"]
    rows[0] = (*rows[0][:6], None, None, *rows[0][8:])

    moves = own_moves(rows)

    assert moves is not None
    assert moves[0].ply == 22


def test_a_last_move_without_an_eval_after_is_dropped() -> None:
    rows = [r for r in game("a", SLIDE_CP) if r[4] == "w"]
    rows[-1] = (*rows[-1][:8], None, None)

    moves = own_moves(rows)

    assert moves is not None
    assert moves[-1].ply == 30


def test_sides_keep_only_movers_in_the_band() -> None:
    found = sides(game("a", SLIDE_CP), 1200, 1300)

    assert list(found) == ["a"]
    assert len(found["a"]) == 1
    assert found["a"][0][0].ply == 20


def test_pick_keeps_one_slide_per_game() -> None:
    rows = game("a", SLIDE_CP) + game("b", SLIDE_CP) + game("c", [30] * 7)

    picked = pick(sides(rows, 1200, 1300), seed=1)

    assert sorted(g for g, _ in picked) == ["a", "b"]
    assert all(s.net >= 10 for _, s in picked)


def test_a_black_slide_uses_the_black_win_chance() -> None:
    # White's eval rises before each Black move, so Black's win chance falls.
    cps = [-cp for cp in SLIDE_CP]
    rows: list[Row] = [
        ("a", 21 + 2 * i, BLACK, "g8f6", "b", 1250, cp, None, cp, None) for i, cp in enumerate(cps)
    ]

    moves = sides(rows, 1200, 1300)["a"][0]

    assert moves[0].win > 60
    assert moves[-1].win < 50
    assert [g for g, _ in pick(sides(rows, 1200, 1300))] == ["a"]
