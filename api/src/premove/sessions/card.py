"""Card sessions (design row D10): 4 positions of one card's idea, own games first.

A card session is an extra session. It is stored with its card in `sessions.concept_key`,
so daily reads skip it. The detector decides the idea through `concepts_for`, never a label.
"""

from collections.abc import Sequence

from premove.concepts.match import THEME_CARDS, concepts_for
from premove.sessions.candidates import (
    anything_here,
    better_moves,
    conversion_misses,
    puzzle_item,
)
from premove.sessions.types import MoveRow, PlannedItem, PuzzleRow

CARD_ITEMS = 4
"""Positions per card session."""

CARD_THEMES: dict[str, str] = {card: theme for theme, card in THEME_CARDS.items()}
"""Card key to the Lichess puzzle theme that may hold it. Other cards fill from own games."""


def card_items(
    key: str, moves: Sequence[MoveRow], puzzles: Sequence[PuzzleRow], target: float
) -> list[PlannedItem]:
    """Picks the positions of one card's session: own games first, then puzzles.

    Own-game items come newest game first, then by ply. Which-blunder items stay out: their
    solution is the played mistake, not the idea. Puzzles come nearest `target` first. An
    item counts only when `concepts_for` names `key`. No position appears twice.

    Args:
        key: The card key.
        moves: The user's fresh analyzed moves.
        puzzles: Puzzles that may show the card.
        target: The puzzle target rating.

    Returns:
        4 core items, or an empty list when fewer than 4 match.
    """
    own = {
        (item.game_id, item.ply): item
        for item in (*conversion_misses(moves), *better_moves(moves), *anything_here(moves))
    }
    by_ply = sorted(moves, key=lambda row: (row.game_id, row.ply))
    newest_first = sorted(by_ply, key=lambda row: row.played_at, reverse=True)
    ordered = [own[(row.game_id, row.ply)] for row in newest_first if (row.game_id, row.ply) in own]
    nearest = sorted(puzzles, key=lambda row: (abs(row.rating - target), row.puzzle_id))
    ordered.extend(puzzle_item(row) for row in nearest)
    taken: list[PlannedItem] = []
    seen: set[str] = set()
    for item in ordered:
        if len(taken) == CARD_ITEMS:
            break
        if item.epd in seen:
            continue
        if key in concepts_for(item.epd, item.solution_uci, item.themes, item.kind):
            seen.add(item.epd)
            taken.append(item)
    return taken if len(taken) == CARD_ITEMS else []
