"""Find the punishment first (design row D3): the arm of each own-game item and its log.

In the predict arm, a wrong move first asks the user for the opponent's best reply. The
show arm shows the refutation at once. The arm hangs on the user and the item, so a
re-test of the item days later keeps it. Puzzles get no arm.
"""

import hashlib
from typing import Any
from uuid import UUID

from premove.sessions.schemas import PunishArm, TodaySession

EVENT = "punish_first"
"""The `events` name of one own-game attempt with its arm."""


def punish_arm(user_id: UUID, item_id: UUID) -> PunishArm:
    """The item's arm for this user. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"d3/{user_id}/{item_id}".encode()).digest()
    return "predict" if digest[0] % 2 == 0 else "show"


def with_arms[S: TodaySession](session: S, user_id: UUID) -> S:
    """A copy of the session with the arm on each own-game item. Puzzles keep None."""
    items = [
        item.model_copy(update={"punish_arm": punish_arm(user_id, item.item_id)})
        if item.source == "user_game"
        else item
        for item in session.items
    ]
    return session.model_copy(update={"items": items})


def punish_props(
    arm: PunishArm, session_id: UUID, item_id: UUID, *, refutations: int, found: int
) -> dict[str, Any]:
    """The event props. The show arm never asks, so it stores 0 found."""
    return {
        "session_id": str(session_id),
        "item_id": str(item_id),
        "arm": arm,
        "refutations": refutations,
        "found": found if arm == "predict" else 0,
    }
