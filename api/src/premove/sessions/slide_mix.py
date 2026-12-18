"""Item mix by slide share (c9 lesson shape D, arm G15).

A user who loses games by slow slides gets more positional own-game items. A user who
loses by sudden mistakes gets more tactical ones. Positional sources are the slide item
and `anything_here` quiet items. Plan: `plans/c9e-slide-mix.md`.
"""

import hashlib
import math
import random
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from premove.sessions.slide_items import slide_games
from premove.sessions.types import MoveRow, PlannedItem

type MixArm = Literal["mix", "fixed"]

EVENT = "slide_mix"
"""Logged per daily build with analyzed games, in both arms and with the flag off."""

MIN_POSITIONAL = 0.15
MAX_POSITIONAL = 0.5
"""The positional share of own-game slots stays in this range (research plan clamp)."""


@dataclass(frozen=True, slots=True)
class SlideShare:
    """How the user's recent games went wrong.

    Attributes:
        games: Analyzed games with own moves.
        slide_games: Games with one slow slide or more.
        sudden_games: Games with an own mistake or blunder.
    """

    games: int
    slide_games: int
    sudden_games: int

    @property
    def positional(self) -> float | None:
        """Slide games over slide plus sudden games, clamped. None when both are 0."""
        total = self.slide_games + self.sudden_games
        if total == 0:
            return None
        return min(MAX_POSITIONAL, max(MIN_POSITIONAL, self.slide_games / total))


def slide_share(moves: Iterable[MoveRow]) -> SlideShare:
    """Counts slide games and sudden-loss games in the owner's unfiltered recent moves."""
    rows: Sequence[MoveRow] = tuple(moves)
    sudden = {row.game_id for row in rows if row.error in ("mistake", "blunder")}
    return SlideShare(
        games=len({row.game_id for row in rows}),
        slide_games=len(slide_games(rows)),
        sudden_games=len(sudden),
    )


def positional_slots(own_max: int, fraction: float, seed: int) -> int:
    """The own-game slots for positional sources: `own_max` times `fraction`, rounded.

    The remainder rounds up with its own chance, so the mean over days matches the
    fraction. The random source is apart from the puzzle picks.
    """
    exact = own_max * fraction
    whole = math.floor(exact)
    return whole + int(random.Random(f"g15/{seed}").random() < exact - whole)


def mix_arm(user_id: UUID) -> MixArm:
    """The user's arm. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"g15/{user_id}".encode()).digest()
    return "mix" if digest[0] % 2 == 0 else "fixed"


def positional_count(plan: Iterable[PlannedItem], slide: PlannedItem | None) -> int:
    """Counts core own-game items from a positional source: the slide item or anything here."""
    return sum(
        item.role == "core"
        and item.source == "user_game"
        and (item == slide or item.kind == "anything_here")
        for item in plan
    )
