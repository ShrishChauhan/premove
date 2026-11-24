"""Our move tags mapped to Lichess puzzle themes. The map only steers puzzle choice."""

from collections import Counter
from collections.abc import Iterable

from premove.sessions.types import Focus, MoveRow

THEME_MAP: dict[str, tuple[str, ...]] = {
    "motif:hangs-piece": ("hangingPiece",),
    "motif:missed-capture": ("hangingPiece",),
    "missed-mate": ("mateIn1", "mateIn2"),
    "phase:endgame": ("endgame",),
    "criticality:critical": ("defensiveMove",),
}
"""Tags with a clear Lichess theme. Other tags steer nothing."""

FOCUS_THEMES: dict[Focus, tuple[str, ...]] = {
    "conversion": ("advantage", "crushing"),
    "better_move": ("hangingPiece", "fork", "pin"),
    "which_blunder": ("defensiveMove",),
    "anything_here": ("quietMove",),
}
"""Lichess themes per focus. A first guess. The transfer check (D7) measures it."""


def focus_themes(moves: Iterable[MoveRow]) -> tuple[str, ...]:
    """Ranks Lichess themes by how often they match the user's errors.

    Counts mapped tags on inaccuracies or worse. Good moves do not count.

    Args:
        moves: The user's analyzed moves.

    Returns:
        Lichess themes, most frequent first, ties by name.
    """
    counts: Counter[str] = Counter()
    for move in moves:
        if move.error == "good":
            continue
        for tag in move.tags:
            counts.update(THEME_MAP.get(tag, ()))
    return tuple(sorted(counts, key=lambda theme: (-counts[theme], theme)))


def puzzle_themes(moves: Iterable[MoveRow], focus: Focus | None) -> tuple[str, ...]:
    """Gives the Lichess themes that core and stretch puzzles prefer.

    The planner and the store both call it, so the puzzle pool and the pick agree.

    Args:
        moves: The user's analyzed moves.
        focus: The agreed training focus, or None.

    Returns:
        The focus themes with a focus, else the themes of the user's errors.
    """
    return FOCUS_THEMES[focus] if focus is not None else focus_themes(moves)
