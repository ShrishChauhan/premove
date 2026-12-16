"""Success target arms (row G8 part 2): core puzzles aim at 70, 80 or 90 % success.

Each user keeps one arm while the rule runs. No trial window. Every rated attempt in a daily
session writes one `success_target` event, in all arms. The metric query is in
`docs/product/growth-retention-and-monetization.md`.
"""

import hashlib
from datetime import date
from typing import Any
from uuid import UUID

SUCCESS_TARGETS = (0.70, 0.80, 0.90)
"""The core success chance of each arm."""

EVENT = "success_target"
"""The `events` name of one rated attempt in a daily session, all arms."""


def success_target(user_id: UUID) -> float:
    """The user's arm. SHA-256 gives the same arm in every process.

    The 70 arm gets 86 of the 256 byte values, the other arms 85 each.
    """
    digest = hashlib.sha256(f"g8/{user_id}".encode()).digest()
    return SUCCESS_TARGETS[digest[0] % len(SUCCESS_TARGETS)]


def success_props(
    user_id: UUID, session_id: UUID, item_id: UUID, day: date, chance: float, solved: bool
) -> dict[str, Any]:
    """The event props: the arm in percent, the predicted success before the update, the result."""
    return {
        "session_id": str(session_id),
        "item_id": str(item_id),
        "day": day.isoformat(),
        "arm": round(100 * success_target(user_id)),
        "chance": round(chance, 4),
        "solved": solved,
    }
