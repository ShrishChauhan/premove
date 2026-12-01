"""The weekly focus proposal: which own-game kind cost the user the most.

Each move counts with the item source rules in `sessions.candidates`, so the proposal
names what the focus trains. A move can count in two kinds, such as a blunder whose best
move is forcing. Each proposal shows one kind, so no sentence counts it twice.
"""

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from premove.sessions.candidates import (
    anything_here,
    better_moves,
    conversion_misses,
    which_blunders,
)
from premove.sessions.types import Focus, MoveRow, PlannedItem
from premove_chess import mover_drop

MIN_MISSES = 2
"""A kind needs this many misses to be proposed."""

ROUND_ORDER: tuple[Focus, ...] = ("conversion", "better_move", "which_blunder", "anything_here")
"""The own-game round order of the planner. It breaks ranking ties."""

type FocusSource = Literal["proposed", "alternative", "chosen"]
"""How the user reached a focus: the top proposal, another ranked kind, or no proposal."""

_SOURCES: dict[Focus, Callable[[Iterable[MoveRow]], list[PlannedItem]]] = {
    "conversion": conversion_misses,
    "better_move": better_moves,
    "which_blunder": which_blunders,
    "anything_here": anything_here,
}


@dataclass(frozen=True, slots=True)
class KindEvidence:
    """The user's misses of one focus kind.

    Attributes:
        kind: The focus kind.
        misses: Moves the kind's item rule picks.
        lost: The sum of the mover's win chance drop over those moves, in points.
    """

    kind: Focus
    misses: int
    lost: float


def evidence(moves: Sequence[MoveRow]) -> list[KindEvidence]:
    """Counts each focus kind in the user's moves, in round order.

    Args:
        moves: The owner's analyzed moves of the newest analyzed games.

    Returns:
        One entry per kind, zero when no move matches.
    """
    by_key = {(move.game_id, move.ply): move for move in moves}
    result: list[KindEvidence] = []
    for kind in ROUND_ORDER:
        picked = [by_key[_key(item)] for item in _SOURCES[kind](moves)]
        lost = sum(mover_drop(m.epd, m.eval_before, m.eval_after) for m in picked)
        result.append(KindEvidence(kind=kind, misses=len(picked), lost=lost))
    return result


def rank(entries: Iterable[KindEvidence]) -> list[KindEvidence]:
    """Ranks the kinds worth proposing, the most points lost first.

    Ranking by points lost keeps inaccuracy-heavy kinds from winning on count alone.
    Ties follow the round order. Kinds with fewer than `MIN_MISSES` misses drop out.
    """
    kept = [entry for entry in entries if entry.misses >= MIN_MISSES]
    return sorted(kept, key=lambda entry: (-entry.lost, ROUND_ORDER.index(entry.kind)))


def source_for(kind: Focus, entries: Sequence[KindEvidence]) -> tuple[FocusSource, int]:
    """How the user reached `kind`, and its misses in the evidence window.

    Args:
        kind: The focus the user agreed to.
        entries: The `evidence` of the user's moves.

    Returns:
        `proposed` for the top ranked kind, `alternative` for another ranked kind, and
        `chosen` for a kind that is not ranked. The misses count even when not ranked.
    """
    ranked = [entry.kind for entry in rank(entries)]
    misses = next((entry.misses for entry in entries if entry.kind == kind), 0)
    if ranked and ranked[0] == kind:
        return "proposed", misses
    if kind in ranked:
        return "alternative", misses
    return "chosen", misses


def _key(item: PlannedItem) -> tuple[UUID, int]:
    # Own-game items always carry their origin. A raise, not an assert: `python -O` strips asserts.
    if item.game_id is None or item.ply is None:
        raise ValueError("An own-game item needs game_id and ply.")
    return item.game_id, item.ply
