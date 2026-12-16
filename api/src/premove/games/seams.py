"""Seams on old games (design row D22): the arm, the trial and the repair matching rule.

A seam joins a Not yet moment in an old game to a Held moment in a newer rated game. Both
come from `focus.receipt.moment`, so both are certified receipts. They match on the same
cue (hanging pieces, the only receipt rule) and the same piece kind. The Held game is
rated and played after the user's first completed session. Pairing is one to one, oldest
first. Plan: `plans/d22-game-seams.md`.
"""

import hashlib
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID

from premove.focus.receipt import Moment

type SeamArm = Literal["seams", "plain"]
"""Seams shows mended tiles inside the trial. Plain shows every tile plain."""

LISTED_EVENT = "games_listed"
"""The `events` name of the first list page of a local day, both arms."""

OPENED_EVENT = "game_opened"
"""The `events` name of one game opened from the list, both arms."""

TRIAL_DAYS = 28
"""Days from the first `games_listed` event that the user keeps an arm."""


@dataclass(frozen=True, slots=True)
class Repair:
    """One seam: a Not yet moment and the Held moment that mends it."""

    missed: Moment
    held: Moment

    @property
    def piece(self) -> str:
        """The piece kind both moments name."""
        return self.missed.piece


def seam_arm(user_id: UUID) -> SeamArm:
    """The user's arm. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"d22/{user_id}".encode()).digest()
    return "seams" if digest[0] % 2 == 0 else "plain"


def in_trial(first: date | None, day: date) -> bool:
    """True with no event yet, or `day` under 28 local days after the first one."""
    return first is None or day < first + timedelta(days=TRIAL_DAYS)


def seams_shown(arm: SeamArm, first: date | None, day: date) -> bool:
    """Whether the list shows seams. After the trial both arms do, so a seam never fades."""
    return arm == "seams" or not in_trial(first, day)


def match_repairs(
    cracks: Sequence[Moment],
    mends: Sequence[Moment],
    rated: Collection[UUID],
    since: datetime | None,
    taken: Collection[tuple[UUID, int]] = (),
) -> list[Repair]:
    """Pairs Not yet moments with later Held moments of the same piece kind.

    Held moments go oldest first. Each mends the oldest unmended Not yet of its piece
    kind that was played in an earlier game.

    Args:
        cracks: Candidate Not yet moments. Held ones are ignored.
        mends: Candidate Held moments. Not yet ones are ignored.
        rated: The ids of rated games. Only a Held in one of them mends.
        since: The user's first completed session. None means no seam.
        taken: `(game_id, ply)` of moments already in a stored seam.

    Returns:
        The new pairs, oldest Held first.
    """
    if since is None:
        return []
    open_cracks = sorted(
        (c for c in cracks if c.outcome == "missed" and _key(c) not in taken), key=_order
    )
    ready = sorted(
        (
            m
            for m in mends
            if m.outcome == "held"
            and m.move.game_id in rated
            and m.move.played_at > since
            and _key(m) not in taken
        ),
        key=_order,
    )
    repairs: list[Repair] = []
    for held in ready:
        match = next(
            (
                c
                for c in open_cracks
                if c.piece == held.piece and c.move.played_at < held.move.played_at
            ),
            None,
        )
        if match is not None:
            open_cracks.remove(match)
            repairs.append(Repair(missed=match, held=held))
    return repairs


def _key(found: Moment) -> tuple[UUID, int]:
    return found.move.game_id, found.move.ply


def _order(found: Moment) -> tuple[datetime, str, int]:
    return found.move.played_at, str(found.move.game_id), found.move.ply
