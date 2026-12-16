"""The card ladder (design row D9): a card climbs met, practised, then seen in your games.

Met: a played attempt showed the card. Practised: `PRACTISE_SOLVES` solves on
`PRACTISE_DAYS` or more local days. Seen: a certified receipt moment in a rated game,
after the card was met. Only a receipt reaches the top step. Plan: `plans/d9-card-ladder.md`.
"""

from collections.abc import Sequence
from datetime import date
from typing import Literal

type CardStep = Literal["met", "practised", "seen"]
"""The highest step a met card has reached."""

PRACTISE_SOLVES = 3
"""Solves a practised card needs."""

PRACTISE_DAYS = 2
"""Local days those solves must span."""

GAME_CARDS = frozenset({"hanging-piece"})
"""Cards with a receipt rule. Only these can reach the top step."""


def reached_steps(met: bool, solve_days: Sequence[date], moments: int) -> list[CardStep]:
    """The steps the card has reached, in ladder order. Empty while the card is locked.

    Seen does not need practised first: each step shows its own proof.

    Args:
        met: A played attempt showed the card.
        solve_days: The local day of each solve of an item that shows the card.
        moments: Certified moments in rated games after the card was met.
    """
    if not met:
        return []
    steps: list[CardStep] = ["met"]
    if len(solve_days) >= PRACTISE_SOLVES and len(set(solve_days)) >= PRACTISE_DAYS:
        steps.append("practised")
    if moments > 0:
        steps.append("seen")
    return steps
