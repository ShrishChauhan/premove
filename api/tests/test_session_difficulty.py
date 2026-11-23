import random
from dataclasses import replace

import pytest
from session_builders import attempt, puzzle_pool

from premove.sessions.difficulty import pick_puzzle, rating_estimate, target_rating
from premove.sessions.types import PuzzleRow


def test_estimate_is_the_median_of_the_newest_20_games() -> None:
    newest_first = [1600] * 20 + [1000] * 5
    assert rating_estimate(newest_first, []) == 1600


def test_estimate_takes_the_middle_of_an_even_count() -> None:
    assert rating_estimate([1400, 1500], []) == 1450


def test_estimate_starts_at_1500_without_games() -> None:
    assert rating_estimate([], []) == 1500


def test_a_win_against_a_harder_puzzle_raises_the_estimate() -> None:
    # Expected score against +200 is 0.24, so the win adds 32 * 0.76.
    assert rating_estimate([1500], [attempt(1700, True, 0)]) == pytest.approx(1524.31, abs=0.01)


def test_a_loss_lowers_the_estimate() -> None:
    assert rating_estimate([1500], [attempt(1500, False, 0)]) == pytest.approx(1484)


def test_only_the_newest_20_attempts_count() -> None:
    old = [attempt(2500, True, minute) for minute in range(5)]
    new = [attempt(1600, minute % 2 == 0, 100 + minute) for minute in range(20)]
    assert rating_estimate([1500], old + new) == rating_estimate([1500], new)


def test_attempts_apply_oldest_first_whatever_the_input_order() -> None:
    attempts = [attempt(1700, True, 0), attempt(1300, False, 1), attempt(1600, True, 2)]
    expected = rating_estimate([1500], attempts)
    assert rating_estimate([1500], list(reversed(attempts))) == expected


def test_target_at_85_percent_is_301_below_the_estimate() -> None:
    assert target_rating(1500, 0.85) == pytest.approx(1198.67, abs=0.01)


def test_target_at_50_percent_is_the_estimate() -> None:
    assert target_rating(1500, 0.5) == pytest.approx(1500)


def test_pick_keeps_puzzles_within_100_first() -> None:
    pool = puzzle_pool([1250, 1350])
    assert pick(pool, 1200).rating == 1250


@pytest.mark.parametrize(("ratings", "expected"), [([1380, 1700], 1380), ([1550, 1700], 1550)])
def test_pick_widens_the_window_to_200_then_400(ratings: list[int], expected: int) -> None:
    assert pick(puzzle_pool(ratings), 1200).rating == expected


def test_pick_gives_none_beyond_400() -> None:
    assert pick_puzzle(puzzle_pool([1700]), 1200, (), frozenset(), random.Random(0)) is None


def test_pick_gives_none_for_an_empty_pool() -> None:
    assert pick_puzzle((), 1200, (), frozenset(), random.Random(0)) is None


def test_pick_prefers_a_theme_match() -> None:
    plain, themed = puzzle_pool([1200, 1290])
    themed = replace(themed, themes=("endgame", "short"))
    chosen = pick_puzzle((plain, themed), 1200, ("endgame",), frozenset(), random.Random(0))
    assert chosen == themed


def test_pick_skips_used_puzzles() -> None:
    pool = puzzle_pool([1200, 1250])
    chosen = pick_puzzle(pool, 1200, (), frozenset({"p00"}), random.Random(0))
    assert chosen is not None and chosen.puzzle_id == "p01"


def test_pick_chooses_among_the_closest_5() -> None:
    pool = puzzle_pool([1200 + 10 * step for step in range(10)])
    picks = {pick(pool, 1200, seed).puzzle_id for seed in range(50)}
    assert picks == {"p00", "p01", "p02", "p03", "p04"}


def test_pick_is_the_same_for_the_same_seed() -> None:
    pool = puzzle_pool([1200 + 10 * step for step in range(10)])
    assert pick(pool, 1200, seed=7) == pick(tuple(reversed(pool)), 1200, seed=7)


def pick(pool: tuple[PuzzleRow, ...], target: float, seed: int = 0) -> PuzzleRow:
    chosen = pick_puzzle(pool, target, (), frozenset(), random.Random(seed))
    assert chosen is not None
    return chosen
