"""Our move tags mapped to Lichess puzzle themes. The map only steers puzzle choice."""

from collections import Counter
from collections.abc import Iterable

from premove.sessions.types import MoveRow

THEME_MAP: dict[str, tuple[str, ...]] = {
    "motif:hangs-piece": ("hangingPiece",),
    "motif:missed-capture": ("hangingPiece",),
    "missed-mate": ("mateIn1", "mateIn2"),
    "phase:endgame": ("endgame",),
    "criticality:critical": ("defensiveMove",),
}
"""Tags with a clear Lichess theme. Other tags steer nothing."""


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
