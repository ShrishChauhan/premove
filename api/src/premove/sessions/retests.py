"""Sibling re-test rules (row G9): grade a try and schedule the theme's card. No database code.

A miss on an item opens one card per detector theme of the item. A later first try at any
item with that theme reviews the card. The grade comes from correctness and think time.
FSRS-6 (`premove_chess.fsrs`) sets the next due day.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from premove_chess.fsrs import AGAIN, EASY, GOOD, HARD, first_state, interval_days, review

EXPECTED_MOVE_MS = 5_000
"""Expected think time per solver move. E5's heuristic gives a critical position 0.33 of the
move budget, and a 10+0 rapid game has a 15 s budget. A puzzle is a critical position."""

SLOW_FACTOR = 3
"""A solve slower than this many expected times is Hard."""

MAX_DAYS = 30
"""The longest wait. FSRS default weights overrate recall (H1b), so a card stays in view."""


@dataclass(frozen=True, slots=True)
class Card:
    """The FSRS state of one user's theme. Days are the user's local days."""

    stability: float
    difficulty: float
    reviews: int
    lapses: int
    reviewed_on: date
    due_on: date


def expected_ms(solution_uci: Sequence[str]) -> int:
    """The expected think time of a line: 5 s per solver move, at least one move."""
    return EXPECTED_MOVE_MS * max(1, (len(solution_uci) + 1) // 2)


def grade(correct: bool, time_ms: int, solution_uci: Sequence[str]) -> int:
    """The FSRS grade of a try.

    A miss is Again. A solve within the expected time is Easy, within 3 times is Good, and
    slower is Hard.
    """
    if not correct:
        return AGAIN
    expected = expected_ms(solution_uci)
    if time_ms <= expected:
        return EASY
    return GOOD if time_ms <= SLOW_FACTOR * expected else HARD


def new_card(day: date) -> Card:
    """The card a first miss opens on `day`."""
    stability, difficulty = first_state(AGAIN)
    return Card(stability, difficulty, 0, 0, day, _due(day, stability))


def next_card(card: Card, grade: int, day: date) -> Card:
    """The card after a review on `day`. The elapsed time is whole local days."""
    elapsed = float((day - card.reviewed_on).days)
    stability, difficulty = review(card.stability, card.difficulty, elapsed, grade)
    return Card(
        stability=stability,
        difficulty=difficulty,
        reviews=card.reviews + 1,
        lapses=card.lapses + int(grade == AGAIN),
        reviewed_on=day,
        due_on=_due(day, stability),
    )


def _due(day: date, stability: float) -> date:
    return day + timedelta(days=interval_days(stability, MAX_DAYS))
