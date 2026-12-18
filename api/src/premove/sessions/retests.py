"""Sibling re-test rules (row G9): grade a try and schedule the theme's card. No database code.

A miss on an item opens one card per detector theme of the item. A later first try at any
item with that theme reviews the card. A catalog puzzle with no detector theme opens a card
per Lichess motif instead (c9), named `motif:<name>`. The grade comes from correctness and
think time. FSRS-6 (`premove_chess.fsrs`) sets the next due day. A due card's seed keys find
siblings.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta

import chess

from premove_chess.fsrs import AGAIN, EASY, GOOD, HARD, first_state, interval_days, review
from premove_chess.similarity import Keys, motif_set, similarity_keys

EXPECTED_MOVE_MS = 5_000
"""Expected think time per solver move. E5's heuristic gives a critical position 0.33 of the
move budget, and a 10+0 rapid game has a 15 s budget. A puzzle is a critical position."""

SLOW_FACTOR = 3
"""A solve slower than this many expected times is Hard."""

MAX_DAYS = 30
"""The longest wait. FSRS default weights overrate recall (H1b), so a card stays in view."""

MOTIF_PREFIX = "motif:"
"""Starts the name of a motif card, so a Lichess `fork` never mixes with the detector's."""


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


def grade(
    correct: bool, time_ms: int, solution_uci: Sequence[str], score: float | None = None
) -> int:
    """The FSRS grade of a try.

    A miss is Again. A solve with a graded score under 1 (c9 PR A) is Hard. Else a solve
    within the expected time is Easy, within 3 times is Good, and slower is Hard.
    """
    if not correct:
        return AGAIN
    if score is not None and score < 1:
        return HARD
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


def motif_of(theme: str) -> str | None:
    """The Lichess motif of a motif card, or None for a detector card."""
    return theme.removeprefix(MOTIF_PREFIX) if theme.startswith(MOTIF_PREFIX) else None


def card_names(
    detected: Iterable[str], lichess: Iterable[str]
) -> tuple[frozenset[str], frozenset[str]]:
    """The cards an item reviews, and the ones a miss may open.

    Args:
        detected: The detector themes of the item's line.
        lichess: The Lichess themes of its catalog puzzle, empty for an own-game item.
    """
    themes = frozenset(detected)
    motifs = frozenset(MOTIF_PREFIX + m for m in motif_set(lichess))
    return themes | motifs, themes or motifs


def seed_keys(
    theme: str, epd: str, line: Sequence[str], ply: int | None, stored: Keys | None
) -> Keys | None:
    """The seed item's G7 keys, narrowed to the card's theme, so every sibling shares it.

    A motif card gets no theme: its siblings come from the Lichess motifs.

    Args:
        theme: The card's name: a detector theme or a motif card.
        epd: The seed position. The solver is to move.
        line: The seed's solution line.
        ply: The origin ply of an own-game seed. It sets the move number for the phase.
        stored: The `puzzle_keys` row of a puzzle seed, if any. Else the keys come from `epd`.

    Returns:
        The keys, or None when the line is not legal.
    """
    if stored is None:
        try:
            board = chess.Board(epd)
            if ply is not None:
                board.fullmove_number = (ply + 1) // 2
            stored = similarity_keys(board, line)
        except ValueError:
            return None
    return replace(stored, themes=() if motif_of(theme) else (theme,))
