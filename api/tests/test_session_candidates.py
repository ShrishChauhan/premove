from session_builders import (
    BLACK_CAPTURE,
    CAPTURE,
    CHECK,
    GAME_A,
    GAME_B,
    PROMOTION,
    at,
    puzzle_pool,
    row,
)

from premove.sessions.candidates import (
    anything_here,
    better_moves,
    conversion_misses,
    last_game_moment,
    puzzle_item,
    which_blunders,
)
from premove.sessions.themes import FOCUS_THEMES, focus_themes, puzzle_themes
from premove_chess import Cp, Mate

# Win chance for White: Cp(300) is 75, Cp(100) is 59, Cp(0) is 50, Cp(-400) is 19.


def test_conversion_miss_from_winning_to_a_draw() -> None:
    miss = row(before=Cp(300), after=Cp(100))
    items = conversion_misses([miss])
    assert [(item.kind, item.solution_uci) for item in items] == [("conversion", ("f3e5",))]


def test_conversion_miss_from_winning_to_a_loss() -> None:
    assert conversion_misses([row(before=Cp(300), after=Cp(-400), error="blunder")])


def test_conversion_miss_from_a_draw_to_a_loss() -> None:
    assert conversion_misses([row(before=Cp(0), after=Cp(-400), error="blunder")])


def test_a_drop_from_60_to_52_is_not_a_conversion_miss() -> None:
    assert not conversion_misses([row(before=Cp(110), after=Cp(22), error="inaccuracy")])


def test_conversion_miss_uses_the_movers_view_for_black() -> None:
    # Black goes from 75 to 59.
    miss = row(epd=BLACK_CAPTURE, move="g8f6", best="e5d4", before=Cp(-300), after=Cp(-100))
    assert conversion_misses([miss])


def test_a_good_move_is_never_a_conversion_miss() -> None:
    assert not conversion_misses([row(before=Cp(300), after=Cp(100), error="good")])


def test_better_move_needs_a_forcing_best_move() -> None:
    capture = row(ply=1)
    check = row(epd=CHECK, move="g1f3", best="f1b5", ply=2)
    promotion = row(epd=PROMOTION, move="e1d2", best="a7a8q", ply=3, error="blunder")
    quiet = row(best="b1c3", move="f1c4", ply=4)
    assert [item.ply for item in better_moves([capture, check, promotion, quiet])] == [1, 2, 3]


def test_better_move_skips_inaccuracies() -> None:
    assert not better_moves([row(error="inaccuracy")])


def test_a_conversion_miss_is_not_also_a_better_move() -> None:
    miss = row(before=Cp(300), after=Cp(100))
    assert conversion_misses([miss]) and not better_moves([miss])


def test_anything_here_takes_quiet_best_moves_from_inaccuracies_up() -> None:
    quiet = row(best="b1c3", error="inaccuracy", ply=1)
    forcing = row(error="inaccuracy", ply=2)
    good = row(best="b1c3", error="good", ply=3)
    items = anything_here([quiet, forcing, good])
    assert [(item.ply, item.kind, item.solution_uci) for item in items] == [
        (1, "anything_here", ("b1c3",))
    ]


def test_which_blunder_asks_for_the_played_move() -> None:
    blunder = row(error="blunder", before=Cp(0), after=Cp(-200))
    items = which_blunders([blunder, row(error="mistake", ply=7)])
    assert [(item.kind, item.solution_uci) for item in items] == [("which_blunder", ("f1c4",))]


def test_candidates_sort_by_game_then_ply() -> None:
    rows = [row(game=GAME_B, ply=3), row(game=GAME_A, ply=9), row(game=GAME_A, ply=4)]
    assert [(item.game_id, item.ply) for item in better_moves(rows)] == [
        (GAME_A, 4),
        (GAME_A, 9),
        (GAME_B, 3),
    ]


def test_own_game_items_keep_their_origin_and_tags() -> None:
    (item,) = better_moves([row(tags=("phase:opening",))])
    assert (item.source, item.game_id, item.ply, item.epd) == ("user_game", GAME_A, 5, CAPTURE)
    assert item.themes == ("phase:opening",)


def test_warm_up_takes_the_newest_games_forcing_error_with_the_highest_drop() -> None:
    newest = at(60)
    rows = [
        row(ply=9, error="inaccuracy", after=Cp(-100), played_at=newest),
        row(ply=11, error="mistake", after=Cp(-250), played_at=newest),
        # Bigger drop, but the best move is quiet.
        row(ply=15, best="b1c3", error="blunder", after=Mate(-3), played_at=newest),
        # Older game, bigger forcing drop.
        row(game=GAME_B, ply=3, error="blunder", after=Mate(-2), played_at=at(0)),
    ]
    moment = last_game_moment(rows)
    assert moment is not None
    assert (moment.game_id, moment.ply, moment.solution_uci) == (GAME_A, 11, ("f3e5",))


def test_warm_up_falls_back_to_the_worst_move() -> None:
    rows = [
        row(ply=4, best="b1c3", error="inaccuracy", after=Cp(-100)),
        row(ply=8, best="b1c3", error="mistake", after=Cp(-250)),
    ]
    moment = last_game_moment(rows)
    assert moment is not None and moment.ply == 8 and moment.kind == "anything_here"


def test_warm_up_breaks_drop_ties_by_the_lowest_ply() -> None:
    rows = [row(ply=12), row(ply=6)]
    moment = last_game_moment(rows)
    assert moment is not None and moment.ply == 6


def test_warm_up_falls_back_to_a_critical_move_the_user_got_right() -> None:
    rows = [
        row(ply=13, move="f3e5", error="good", after=Cp(0), tags=("criticality:critical",)),
        row(ply=7, move="f3e5", error="good", after=Cp(0), tags=("criticality:critical",)),
        row(ply=3, move="f3e5", error="good", after=Cp(0)),
    ]
    moment = last_game_moment(rows)
    assert moment is not None
    assert (moment.ply, moment.solution_uci, moment.kind) == (7, ("f3e5",), "better_move")


def test_warm_up_is_none_when_the_newest_game_has_nothing() -> None:
    assert last_game_moment([row(error="good", after=Cp(0))]) is None
    assert last_game_moment([]) is None


def test_puzzle_item_plays_the_opponents_first_move() -> None:
    (puzzle,) = puzzle_pool([1400])
    item = puzzle_item(puzzle)
    assert item.epd == "rnbqkbnr/pppppppp/8/8/8/P7/1PPPPPPP/RNBQKBNR b KQkq -"
    assert item.solution_uci == puzzle.moves[1:]
    assert (item.kind, item.source, item.puzzle_id, item.rating) == (
        "puzzle",
        "lichess_puzzle",
        "p00",
        1400,
    )


def test_focus_themes_count_tags_on_errors_only() -> None:
    rows = [
        row(error="mistake", tags=("phase:endgame", "motif:hangs-piece")),
        row(error="blunder", tags=("phase:endgame", "missed-mate")),
        row(error="inaccuracy", tags=("motif:missed-capture",)),
        row(error="good", tags=("missed-mate", "missed-mate")),
    ]
    assert focus_themes(rows) == ("endgame", "hangingPiece", "mateIn1", "mateIn2")


def test_puzzle_themes_follow_the_focus_when_there_is_one() -> None:
    rows = [row(error="mistake", tags=("phase:endgame",))]
    assert puzzle_themes(rows, None) == ("endgame",)
    assert puzzle_themes(rows, "anything_here") == FOCUS_THEMES["anything_here"]


def test_every_focus_has_themes() -> None:
    assert set(FOCUS_THEMES) == {"conversion", "better_move", "which_blunder", "anything_here"}
    assert all(FOCUS_THEMES.values())
