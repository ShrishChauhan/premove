"""How sure? (design row D20): the arm, the trial window and the event props.

In the sure arm, the user marks each first try as sure or a guess. The plain arm plays as
before. Each user keeps one arm for 21 days from the first logged attempt. Daily sessions
only. The return rule lives in `returns`.
"""

import hashlib
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from premove.sessions.schemas import Confidence, HowSureArm

EVENT = "how_sure"
"""The `events` name of one attempt in the trial, both arms."""

TRIAL_DAYS = 21
"""Days from the first logged attempt that the user keeps an arm."""


def how_sure_arm(user_id: UUID) -> HowSureArm:
    """The user's arm. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"d20/{user_id}".encode()).digest()
    return "sure" if digest[0] % 2 == 0 else "plain"


def in_trial(first: date | None, day: date) -> bool:
    """True with no event yet, or `day` under 21 local days after the first one."""
    return first is None or day < first + timedelta(days=TRIAL_DAYS)


def how_sure_props(
    arm: HowSureArm, session_id: UUID, item_id: UUID, day: date, confidence: Confidence | None
) -> dict[str, Any]:
    """The event props. The plain arm shows no toggle, so it stores no confidence."""
    return {
        "session_id": str(session_id),
        "item_id": str(item_id),
        "day": day.isoformat(),
        "arm": arm,
        "confidence": confidence if arm == "sure" else None,
    }
