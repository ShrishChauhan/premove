"""User rating and puzzle choice. Core items aim at the user's success target (row G8)."""

import math
import random
import statistics
from collections.abc import Sequence

from premove.sessions.types import PuzzleRow
from premove_chess.item_elo import expected

START_RATING = 1500
"""The estimate for a user with no games."""

WINDOW = 20
"""Game ratings the prior reads, newest first."""

PICK_WINDOWS = (100, 200, 400)
"""Rating distances `pick_puzzle` tries in order."""

PICK_AMONG = 5
"""The seeded choice is among this many closest puzzles."""


def user_rating(game_ratings: Sequence[int], offset: float) -> float:
    """The user's puzzle rating: the game-rating prior plus the learned offset (row G8).

    The prior is the median of the newest 20 game ratings, else 1500. It mixes speeds, so a
    blitz and a rapid rating count the same. `users.elo_offset` holds what rated attempts
    taught. New games move the prior and keep the offset.

    Args:
        game_ratings: The user's game ratings, newest first.
        offset: The stored Elo offset.

    Returns:
        The rating. 1500 with no games and no offset.
    """
    newest = game_ratings[:WINDOW]
    prior = float(statistics.median(newest)) if newest else float(START_RATING)
    return prior + offset


def target_rating(estimate: float, success: float) -> float:
    """Gives the puzzle rating the user solves with the given chance, by the Elo formula.

    At 0.85 the target is the rating minus 301. At 0.5 it is the rating.

    Args:
        estimate: The user's rating.
        success: The wanted success chance, between 0 and 1.

    Returns:
        The target puzzle rating.
    """
    return estimate - 400 * math.log10(success / (1 - success))


def pick_puzzle(
    pool: Sequence[PuzzleRow],
    user: float,
    target: float,
    themes: Sequence[str],
    used: frozenset[str] | set[str],
    rng: random.Random,
) -> PuzzleRow | None:
    """Picks one unused puzzle whose predicted success is nearest the target's.

    A puzzle's rating is its stored item rating, else its puzzle rating. Keeps puzzles
    within 100 of the target, else 200, else 400. Inside that window it prefers puzzles with
    any of `themes`. It sorts by the distance of the predicted success from the target's
    success, then puzzle id, so the pool order never matters. It picks with `rng` among the
    closest 5.

    Args:
        pool: The puzzles to pick from.
        user: The user's rating.
        target: The target rating.
        themes: Lichess themes to prefer.
        used: Puzzle ids to skip.
        rng: The seeded random source.

    Returns:
        The puzzle, or None when no unused puzzle is within 400.
    """
    unused = [puzzle for puzzle in pool if puzzle.puzzle_id not in used]
    for window in PICK_WINDOWS:
        near = [puzzle for puzzle in unused if abs(puzzle.strength - target) <= window]
        if near:
            break
    else:
        return None
    wanted = set(themes)
    themed = [puzzle for puzzle in near if wanted.intersection(puzzle.themes)]
    success = expected(user, target)
    ranked = sorted(
        themed or near,
        key=lambda p: (abs(expected(user, p.strength) - success), p.puzzle_id),
    )
    return rng.choice(ranked[:PICK_AMONG])
