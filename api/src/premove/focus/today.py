"""Today's focus (design row D13): two session themes, the coach's pick and the trial arm. Pure.

The pick is the top ranked focus kind. Its reason is the kind's evidence sentence, filled
with counts from stored engine facts and tags. No LLM. Each user gets one arm for
`TRIAL_DAYS` days: `choice` shows both themes, `assigned` shows the pick only.
"""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Literal
from uuid import UUID

from premove.focus.proposal import ROUND_ORDER, KindEvidence, rank
from premove.focus.templates import evidence_text
from premove.sessions.types import Focus

type Arm = Literal["choice", "assigned"]
"""The trial arm: the user picks one of two themes, or the coach's pick is today's focus."""

TRIAL_DAYS = 14
"""The trial runs this many local days from the user's first offer."""


@dataclass(frozen=True, slots=True)
class TodayOffer:
    """Today's two themes.

    Attributes:
        pick: The coach's pick, the kind that lost the most points.
        other: The second theme.
        reason: The pick's evidence sentence.
    """

    pick: Focus
    other: Focus
    reason: str


def today_offer(entries: Sequence[KindEvidence], games: int) -> TodayOffer | None:
    """Builds today's offer from the user's evidence per focus kind.

    Args:
        entries: The `evidence` of the user's newest analyzed moves.
        games: How many analyzed games the moves come from.

    Returns:
        The offer, or None when no kind has enough misses. The coach never picks blind.
    """
    ranked = rank(entries)
    if not ranked:
        return None
    pick = ranked[0]
    # The other theme ignores the miss floor, so a second theme always exists.
    by_lost = sorted(entries, key=lambda e: (-e.lost, ROUND_ORDER.index(e.kind)))
    others = [e.kind for e in by_lost if e.kind != pick.kind]
    others += [kind for kind in ROUND_ORDER if kind != pick.kind and kind not in others]
    return TodayOffer(
        pick=pick.kind, other=others[0], reason=evidence_text(pick.kind, pick.misses, games)
    )


def assign_arm(user_id: UUID) -> Arm:
    """The user's trial arm. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"d13/{user_id}".encode()).digest()
    return "choice" if digest[0] % 2 == 0 else "assigned"


def in_trial(first_day: date | None, day: date) -> bool:
    """Whether `day` falls in the user's trial. No offer yet means the trial can start."""
    return first_day is None or (day - first_day).days < TRIAL_DAYS
