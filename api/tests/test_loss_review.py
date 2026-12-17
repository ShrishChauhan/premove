"""Loss review (row G13): the arm and the critical moments of a lost game. Pure."""

from uuid import uuid4

from session_builders import CAPTURE, WHITE_POSITIONS, row

from premove.games.seams import seam_arm
from premove.sessions.loss_review import (
    REVIEW_ITEMS,
    critical_moments,
    review_arm,
    review_key,
)
from premove_chess import Cp

QUIET, PLAYED, BEST = WHITE_POSITIONS[1]


def test_the_arm_is_stable_per_user() -> None:
    user = uuid4()
    assert review_arm(user) == review_arm(user)


def test_the_arms_split_near_half() -> None:
    arms = [review_arm(uuid4()) for _ in range(200)]
    assert 70 <= arms.count("review") <= 130


def test_the_arm_is_salted_apart_from_d22() -> None:
    users = [uuid4() for _ in range(50)]
    same = [(review_arm(u) == "review") == (seam_arm(u) == "seams") for u in users]
    assert not all(same)
    assert any(same)


def test_the_key_names_the_game() -> None:
    game = uuid4()
    assert review_key(game) == f"loss-review:{game}"


def test_the_largest_drop_comes_first_then_the_next() -> None:
    small = row(ply=5, before=Cp(0), after=Cp(-150))
    large = row(ply=9, epd=QUIET, move=PLAYED, best=BEST, before=Cp(0), after=Cp(-600))
    middle = row(ply=13, before=Cp(0), after=Cp(-300))

    items = critical_moments([small, large, middle])

    assert REVIEW_ITEMS == 2
    assert [item.ply for item in items] == [9, 13]


def test_a_drop_tie_goes_to_the_lower_ply() -> None:
    items = critical_moments([row(ply=11), row(ply=7), row(ply=9)])
    assert [item.ply for item in items] == [7, 9]


def test_inaccuracies_and_good_moves_never_count() -> None:
    moves = [
        row(ply=5, error="inaccuracy", after=Cp(-900)),
        row(ply=7, error="good", after=Cp(-900)),
        row(ply=9, error="blunder", after=Cp(-200)),
    ]
    assert [item.ply for item in critical_moments(moves)] == [9]


def test_a_game_with_no_mistake_has_no_moment() -> None:
    assert critical_moments([row(error="inaccuracy"), row(ply=7, error="good")]) == []
    assert critical_moments([]) == []


def test_kinds_follow_the_planner() -> None:
    forcing = row(ply=5, epd=CAPTURE, before=Cp(0), after=Cp(-200))
    quiet = row(ply=7, epd=QUIET, move=PLAYED, best=BEST, before=Cp(0), after=Cp(-250))
    thrown = row(ply=9, before=Cp(300), after=Cp(-300))

    kinds = {item.ply: item.kind for item in critical_moments([forcing, quiet, thrown])}
    first = critical_moments([forcing])[0]

    assert kinds == {9: "conversion", 7: "anything_here"}
    assert (first.kind, first.solution_uci, first.source) == ("better_move", ("f3e5",), "user_game")
