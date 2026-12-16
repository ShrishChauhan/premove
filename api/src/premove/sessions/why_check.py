"""Why check before the answer (row G4): the arm of each item and its stored values.

In the on arm, the user picks what the best move does before playing it. The browser builds
the options from the item search. The off arm plays as before. The arm hangs on the user and
the item, so a re-test keeps it. `attempts.why_arm` stores it in both arms when the browser
built a check, so both arms compare on the same items. No event: the attempt row is the log.
"""

import hashlib
from uuid import UUID

from premove.sessions.schemas import TodaySession, WhyArm, WhySent, WorkedSent

NO_ARM_KINDS = frozenset({"which_blunder"})
"""Kinds with no why check: a which-blunder item is already a pick and has no best move."""


def why_arm(user_id: UUID, item_id: UUID) -> WhyArm:
    """The item's arm for this user. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"g4/{user_id}/{item_id}".encode()).digest()
    return "on" if digest[0] % 2 == 0 else "off"


def with_why[S: TodaySession](session: S, user_id: UUID) -> S:
    """A copy of the session with the arm on each item that can ask.

    Which-blunder items and D23 worked examples keep None.
    """
    items = [
        item.model_copy(update={"why_arm": why_arm(user_id, item.item_id)})
        if item.kind not in NO_ARM_KINDS and item.worked is None
        else item
        for item in session.items
    ]
    return session.model_copy(update={"items": items})


def why_values(
    arm: WhyArm, sent: WhySent | None, *, kind: str, worked: WorkedSent | None
) -> tuple[WhyArm | None, bool | None]:
    """The `why_arm` and `why_right` values of one attempt.

    Args:
        arm: The arm the server computes for the user and the item.
        sent: The body's `why_check`. None when the browser built no check.
        kind: The item's stored kind.
        worked: The body's D23 value. A worked item has no arm.

    Returns:
        The on arm with a pick stores the arm and whether it was right. The off arm with no
        pick stores the arm only. Anything else stores nothing.
    """
    if sent is None or kind in NO_ARM_KINDS or worked is not None:
        return None, None
    if arm == "on" and sent in ("right", "wrong"):
        return "on", sent == "right"
    if arm == "off" and sent == "unpicked":
        return "off", None
    return None, None
