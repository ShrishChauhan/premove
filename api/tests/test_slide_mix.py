"""Item mix by slide share (c9 shape D): the share, the slot split and the G15 arm. Pure."""

from uuid import uuid4

import pytest
from session_builders import GAME_A, GAME_B, row
from test_slide_items import slide_game

from premove.sessions.slide_items import slide_arm
from premove.sessions.slide_mix import (
    SlideShare,
    mix_arm,
    positional_count,
    positional_slots,
    slide_share,
)
from premove.sessions.types import PlannedItem
from premove_chess import Cp


def test_the_share_counts_slide_games_and_sudden_games() -> None:
    sudden = row(before=Cp(0), after=Cp(-300), error="blunder", game=GAME_B, ply=9)
    share = slide_share([*slide_game(GAME_A), sudden])
    assert share == SlideShare(games=2, slide_games=1, sudden_games=1)


def test_a_game_can_be_a_slide_game_and_a_sudden_game() -> None:
    rows = slide_game(GAME_A)
    rows.append(row(before=Cp(-240), after=Cp(-700), error="mistake", ply=31))
    assert slide_share(rows) == SlideShare(games=1, slide_games=1, sudden_games=1)


def test_inaccuracies_are_not_sudden_losses() -> None:
    rows = [row(error="inaccuracy", game=GAME_A), row(error="good", game=GAME_B)]
    assert slide_share(rows) == SlideShare(games=2, slide_games=0, sudden_games=0)


def test_no_moves_give_no_games() -> None:
    assert slide_share([]) == SlideShare(games=0, slide_games=0, sudden_games=0)


@pytest.mark.parametrize(
    ("slides", "sudden", "fraction"),
    [(1, 1, 0.5), (3, 1, 0.5), (1, 3, 0.25), (1, 9, 0.15), (0, 4, 0.15), (2, 0, 0.5)],
)
def test_the_positional_fraction_is_clamped_to_15_to_50_percent(
    slides: int, sudden: int, fraction: float
) -> None:
    share = SlideShare(games=10, slide_games=slides, sudden_games=sudden)
    assert share.positional == pytest.approx(fraction)


def test_no_slides_and_no_sudden_losses_give_no_fraction() -> None:
    assert SlideShare(games=5, slide_games=0, sudden_games=0).positional is None


def test_slots_round_the_fraction_up_or_down() -> None:
    for seed in range(50):
        assert positional_slots(3, 0.5, seed) in (1, 2)
        assert positional_slots(3, 0.15, seed) in (0, 1)
        assert positional_slots(1, 0.25, seed) in (0, 1)
        assert positional_slots(0, 0.5, seed) == 0


def test_slots_match_the_fraction_on_average() -> None:
    mean = sum(positional_slots(3, 0.25, seed) for seed in range(2000)) / 2000
    assert mean == pytest.approx(0.75, abs=0.05)


def test_the_same_seed_gives_the_same_slots() -> None:
    assert [positional_slots(3, 0.4, s) for s in range(20)] == [
        positional_slots(3, 0.4, s) for s in range(20)
    ]


def test_the_arm_is_stable_and_splits_users() -> None:
    users = [uuid4() for _ in range(400)]
    arms = [mix_arm(user) for user in users]
    assert arms == [mix_arm(user) for user in users]
    assert 140 < arms.count("mix") < 260


def test_the_g15_arm_is_independent_of_g14() -> None:
    users = [uuid4() for _ in range(400)]
    both = sum(mix_arm(u) == "mix" and slide_arm(u) == "slide" for u in users)
    assert 60 < both < 140


def test_positional_count_reads_core_own_game_items() -> None:
    quiet = PlannedItem("core", "anything_here", "user_game", "e1", ("e2e4",))
    slide = PlannedItem("core", "better_move", "user_game", "e2", ("e2e4",))
    tactic = PlannedItem("core", "better_move", "user_game", "e3", ("e2e4",))
    warm_up = PlannedItem("warm_up", "anything_here", "user_game", "e4", ("e2e4",))
    puzzle = PlannedItem("core", "puzzle", "lichess_puzzle", "e5", ("e2e4",))
    plan = [warm_up, quiet, slide, tactic, puzzle]
    assert positional_count(plan, slide) == 2
    assert positional_count(plan, None) == 1
