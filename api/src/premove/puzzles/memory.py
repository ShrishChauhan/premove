"""Recurrence counts and the coach memory line (G7). Pure: the caller loads the rows.

A memory line tells the user how often they missed the item's idea in real games. It is a
template over stored engine facts. No LLM writes it.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from uuid import UUID

import chess

from premove_chess.themes import THEMES, Theme, tag_line

MEMORY_GAMES = 50
"""The newest analyzed games a recurrence count reads."""


@dataclass(frozen=True)
class Miss:
    """One of the owner's mistakes or blunders, with the first engine line before it."""

    game_id: UUID
    ply: int
    epd: str
    best_line: tuple[str, ...]


@dataclass(frozen=True)
class Recurrence:
    """How many games held a miss of `theme`, and the move number of the newest one."""

    theme: Theme
    count: int
    last_move: int


def move_number(ply: int) -> int:
    """The move number of a ply. Ply 1 is White's first move."""
    return (ply + 1) // 2


def recurrence(misses: Sequence[Miss], themes: Collection[str]) -> Recurrence | None:
    """The seed theme the user missed in the most games.

    Args:
        misses: The owner's misses, newest game first and the latest ply first in a game.
        themes: The seed's detector themes.

    Returns:
        The theme with the most games, ties in library order. None when no miss shares a
        theme. A miss shares a theme when `tag_line` finds it on the miss's engine line.
    """
    games: dict[Theme, set[UUID]] = {}
    newest: dict[Theme, int] = {}
    for miss in misses:
        try:
            found = tag_line(chess.Board(miss.epd), miss.best_line)
        except ValueError:
            continue
        for theme in found & set(themes):
            games.setdefault(theme, set()).add(miss.game_id)
            newest.setdefault(theme, move_number(miss.ply))
    if not games:
        return None
    best = max(THEMES, key=lambda theme: (len(games.get(theme, ())), -THEMES.index(theme)))
    return Recurrence(theme=best, count=len(games[best]), last_move=newest[best])


def memory_line(title: str, count: int, games: int, last_move: int) -> str | None:
    """The coach memory line, or None when the user never missed the idea.

    Args:
        title: The concept card title, such as "Fork".
        count: Games with a miss of the idea.
        games: Analyzed games read, at most `MEMORY_GAMES`.
        last_move: The move number of the newest miss.
    """
    if count < 1:
        return None
    if count >= 2:
        return (
            f"{title}: you missed this idea in {count} of your last {games} games."
            f" The latest was move {last_move}."
        )
    window = "your last game" if games == 1 else f"your last {games} games"
    return f"{title}: you missed this idea once in {window}, on move {last_move}."
