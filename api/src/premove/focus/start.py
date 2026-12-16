"""Thin data feels like a start (design row D24): Today for a user with under 5 imported games.

Today leads with one certified moment from the games there are, then the bank positions,
then a bar of the games still to import. Plan: `plans/d24-thin-data.md`.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from premove.focus.receipt import Receipt, ReceiptMove, moment

THIN_GAMES = 5
"""Under this many imported games, Today shows the start."""

START_CARD = "hanging-piece"
"""The idea of every certified moment. Only the hanging-pieces detector certifies one."""

START_EVENT = "thin_start"
"""Marks the cohort: once on the first start, once more when its first moment shows."""


@dataclass(frozen=True, slots=True)
class Bar:
    """The 5-step bar: the imported games, the games left and its line."""

    games: int
    left: int
    text: str


def start_bar(games: int) -> Bar | None:
    """The bar for `games` imported games. None at 5 or more: the user's games lead then."""
    if games >= THIN_GAMES:
        return None
    left = THIN_GAMES - max(games, 0)
    noun = "game" if left == 1 else "games"
    return Bar(
        games=THIN_GAMES - left, left=left, text=f"{left} more {noun} and they lead every session."
    )


def start_moment(moves: Sequence[ReceiptMove]) -> Receipt | None:
    """The moment Today leads with, and the sample beside it.

    The moves are the owner's, newest game first, in ply order. Each goes through the D2
    rule, so the engine grade and the board detector agree. The first held moment leads.
    With none held, the first miss leads. None when no move is a moment.
    """
    moments = [found for found in map(moment, moves) if found is not None]
    if not moments:
        return None
    shown = next((found for found in moments if found.outcome == "held"), moments[0])
    return Receipt(
        shown=shown,
        games=len({move.game_id for move in moves}),
        came_up=len(moments),
        held=sum(found.outcome == "held" for found in moments),
    )
