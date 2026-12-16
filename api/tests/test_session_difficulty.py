import random
from dataclasses import replace

import pytest
from session_builders import puzzle_pool

from premove.sessions.difficulty import pick_puzzle, target_rating, user_rating
from premove.sessions.types import PuzzleRow


def test_user_rating_is_the_median_of_the_newest_20_games() -> None:
    newest_first = [1600] * 20 + [1000] * 5
    assert user_rating(newest_first, 0.0) == 1600


def test_user_rating_takes_the_middle_of_an_even_count() -> None:
    assert user_rating([1400, 1500], 0.0) == 1450


def test_user_rating_starts_at_1500_without_games() -> None:
    assert user_rating([], 0.0) == 1500


def test_user_rating_adds_the_learned_offset() -> None:
    assert user_rating([1400, 1500], -32.5) == pytest.approx(1417.5)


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
    assert pick_puzzle(puzzle_pool([1700]), 1200, 1200, (), frozenset(), random.Random(0)) is None


def test_pick_gives_none_for_an_empty_pool() -> None:
    assert pick_puzzle((), 1200, 1200, (), frozenset(), random.Random(0)) is None


def test_pick_prefers_a_theme_match() -> None:
    plain, themed = puzzle_pool([1200, 1290])
    themed = replace(themed, themes=("endgame", "short"))
    chosen = pick_puzzle((plain, themed), 1200, 1200, ("endgame",), frozenset(), random.Random(0))
    assert chosen == themed


def test_pick_skips_used_puzzles() -> None:
    pool = puzzle_pool([1200, 1250])
    chosen = pick_puzzle(pool, 1200, 1200, (), frozenset({"p00"}), random.Random(0))
    assert chosen is not None and chosen.puzzle_id == "p01"


def test_pick_chooses_among_the_closest_5() -> None:
    pool = puzzle_pool([1200 + 10 * step for step in range(10)])
    picks = {pick(pool, 1200, seed).puzzle_id for seed in range(50)}
    assert picks == {"p00", "p01", "p02", "p03", "p04"}


def test_pick_is_the_same_for_the_same_seed() -> None:
    pool = puzzle_pool([1200 + 10 * step for step in range(10)])
    assert pick(pool, 1200, seed=7) == pick(tuple(reversed(pool)), 1200, seed=7)


def test_pick_ranks_by_predicted_success_not_rating_distance() -> None:
    # The target is 80 % for a 1500 user, rating 1259.2. Puzzle 1309 is nearer in rating
    # than 1209, but 1209 is nearer in success: 84.2 % against 75.0 %.
    pool = puzzle_pool([1249, 1269, 1229, 1289, 1309, 1209])
    target = target_rating(1500, 0.8)
    picks = {pick(pool, target, seed, user=1500).puzzle_id for seed in range(50)}
    assert picks == {"p00", "p01", "p02", "p03", "p05"}


def test_pick_reads_the_stored_item_rating_first() -> None:
    near, far = puzzle_pool([1700, 1200])
    pool = (replace(near, elo=1210.0), replace(far, elo=1690.0))
    assert pick(pool, 1200).puzzle_id == "p00"


def pick(
    pool: tuple[PuzzleRow, ...], target: float, seed: int = 0, user: float | None = None
) -> PuzzleRow:
    rater = target if user is None else user
    chosen = pick_puzzle(pool, rater, target, (), frozenset(), random.Random(seed))
    assert chosen is not None
    return chosen
