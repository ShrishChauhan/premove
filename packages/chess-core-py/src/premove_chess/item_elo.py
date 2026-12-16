"""Item Elo (row G8): one update rule for a user's rating and an item's rating.

Ratings use the Elo scale: 400 points is a factor of 10 in the odds of a solve. The step
shrinks with the attempts a rating has seen, K / (1 + 0.05 n). That is the uncertainty rule
of Elo for education (Pelanek, 2016), as row H1a fit it on real attempts. The API rates
attempts with it, and the ML check replays H1 data through it.
"""

import math
from dataclasses import dataclass

LOGIT_POINTS = 400 / math.log(10)
"""Elo points per logit unit, about 173.7."""

SLOPE = 0.05
"""How fast the step shrinks with attempts. H1a's value."""

K_USER = 0.2 * LOGIT_POINTS
"""The user's first step, about 35 points. H1a picked 0.2 logit on October attempts."""

K_ITEM = 0.1 * LOGIT_POINTS
"""The item's first step, about 17 points. H1 data cannot tune it: each position is seen once.
Puzzle priors come from many Lichess plays, so the item moves less than the user."""


@dataclass(frozen=True, slots=True)
class Rating:
    """A rating and the rated attempts behind it."""

    value: float
    attempts: int = 0


def expected(user: float, item: float) -> float:
    """The chance that a user of rating `user` solves an item of rating `item`."""
    return 1 / (1 + 10 ** ((item - user) / 400))


def step(k: float, attempts: int) -> float:
    """The step after `attempts` rated attempts: K / (1 + 0.05 n)."""
    return k / (1 + SLOPE * attempts)


def update(
    user: Rating, item: Rating, solved: bool, k_user: float = K_USER, k_item: float = K_ITEM
) -> tuple[Rating, Rating]:
    """Moves both ratings after one attempt, each by its own step times the surprise.

    Args:
        user: The user's rating before the attempt.
        item: The item's rating before the attempt.
        solved: The user solved the item.
        k_user: The user's first step in points.
        k_item: The item's first step in points. 0 keeps the item fixed.

    Returns:
        The user's and the item's new ratings. Each count grows by one.
    """
    error = int(solved) - expected(user.value, item.value)
    return (
        Rating(user.value + step(k_user, user.attempts) * error, user.attempts + 1),
        Rating(item.value - step(k_item, item.attempts) * error, item.attempts + 1),
    )
