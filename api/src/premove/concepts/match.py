"""Which concept cards an item shows. Our detector and the item's tags decide, never a label.

Lichess puzzle themes sit in `items.themes` too. They never unlock a card on their own:
tactics cards come only from `tag_line` on the item's solution.
"""

from collections.abc import Sequence

import chess

from premove_chess.themes import Theme, tag_line

THEME_CARDS: dict[Theme, str] = {
    "mateIn1": "mate-in-1",
    "mateIn2": "mate-in-2",
    "backRankMate": "back-rank-mate",
    "doubleCheck": "double-check",
    "discoveredAttack": "discovered-attack",
    "fork": "fork",
    "pin": "pin",
    "skewer": "skewer",
    "hangingPiece": "hanging-piece",
    "trappedPiece": "trapped-piece",
}
"""Detector theme to tactics card."""

TAG_CARDS: dict[str, str] = {
    "center:open": "open-center",
    "center:closed": "closed-center",
    "time:rushed-critical": "slow-down-critical",
    "time:slow-flexible": "save-time-easy",
}
"""Own-game move tag to middlegame or practical card."""

KIND_CARDS: dict[str, str] = {"conversion": "convert-winning-position"}
"""Item kind to practical card."""

CARD_KEYS: tuple[str, ...] = (
    *THEME_CARDS.values(),
    *TAG_CARDS.values(),
    *KIND_CARDS.values(),
)
"""Every card this module can return, in library order. The migration seeds each one."""


def concepts_for(
    epd: str, solution_uci: Sequence[str], themes: Sequence[str], kind: str
) -> list[str]:
    """The concept cards an item shows, in library order.

    Args:
        epd: The item's position, with the solver to move.
        solution_uci: The solution line, solver first. Own-game items hold one move.
        themes: The item's tags. Lichess labels in it are ignored.
        kind: The item's stored kind.

    Returns:
        Card keys from `CARD_KEYS`. An illegal line gives the tag and kind cards only.
    """
    found: set[str] = set()
    try:
        found.update(THEME_CARDS[theme] for theme in tag_line(chess.Board(epd), solution_uci))
    except ValueError:
        # A bad stored line must not break today's session. The error holds no position.
        pass
    found.update(TAG_CARDS[tag] for tag in themes if tag in TAG_CARDS)
    if kind in KIND_CARDS:
        found.add(KIND_CARDS[kind])
    return [key for key in CARD_KEYS if key in found]
