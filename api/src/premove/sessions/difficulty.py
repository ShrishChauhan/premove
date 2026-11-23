"""Rating estimate and puzzle choice. Items aim at about 85 % success."""

import math
import random
import statistics
from collections.abc import Sequence

from premove.sessions.types import PuzzleRow, RatedAttempt

START_RATING = 1500
"""The estimate for a user with no games."""

WINDOW = 20
"""Games and attempts the estimate reads, newest first."""

K_FACTOR = 32
"""Elo step per attempt."""

PICK_WINDOWS = (100, 200, 400)
"""Rating distances `pick_puzzle` tries in order."""

PICK_AMONG = 5
"""The seeded choice is among this many closest puzzles."""


def rating_estimate(game_ratings: Sequence[int], attempts: Sequence[RatedAttempt]) -> float:
    """Estimates the user's puzzle rating.

    Starts at the median of the newest 20 game ratings. The estimate mixes speeds,
    so a blitz and a rapid rating count the same. Then one Elo update per attempt over
    the newest 20 attempts, oldest first. The window makes it stateless: each night
    recomputes it from the same data.

    Args:
        game_ratings: The user's game ratings, newest first.
        attempts: Attempts on rated items, in any order.

    Returns:
        The estimate. 1500 with no games and no attempts.
    """
    newest = game_ratings[:WINDOW]
    estimate = float(statistics.median(newest)) if newest else float(START_RATING)
    recent = sorted(attempts, key=lambda attempt: attempt.created_at)[-WINDOW:]
    for attempt in recent:
        expected = 1 / (1 + 10 ** ((attempt.rating - estimate) / 400))
        estimate += K_FACTOR * (int(attempt.correct) - expected)
    return estimate


def target_rating(estimate: float, success: float) -> float:
    """Gives the puzzle rating the user solves with the given chance, by the Elo formula.

    At 0.85 the target is the estimate minus 301. At 0.5 it is the estimate.

    Args:
        estimate: The user's rating estimate.
        success: The wanted success chance, between 0 and 1.

    Returns:
        The target puzzle rating.
    """
    return estimate - 400 * math.log10(success / (1 - success))


def pick_puzzle(
    pool: Sequence[PuzzleRow],
    target: float,
    themes: Sequence[str],
    used: frozenset[str] | set[str],
    rng: random.Random,
) -> PuzzleRow | None:
    """Picks one unused puzzle near the target rating.

    Keeps puzzles within 100 of the target, else 200, else 400. Inside that window it
    prefers puzzles with any of `themes`. It sorts by distance, then puzzle id, so the
    pool order never matters, and picks with `rng` among the closest 5.

    Args:
        pool: The puzzles to pick from.
        target: The target rating.
        themes: Lichess themes to prefer.
        used: Puzzle ids to skip.
        rng: The seeded random source.

    Returns:
        The puzzle, or None when no unused puzzle is within 400.
    """
    unused = [puzzle for puzzle in pool if puzzle.puzzle_id not in used]
    for window in PICK_WINDOWS:
        near = [puzzle for puzzle in unused if abs(puzzle.rating - target) <= window]
        if near:
            break
    else:
        return None
    wanted = set(themes)
    themed = [puzzle for puzzle in near if wanted.intersection(puzzle.themes)]
    ranked = sorted(themed or near, key=lambda p: (abs(p.rating - target), p.puzzle_id))
    return rng.choice(ranked[:PICK_AMONG])
