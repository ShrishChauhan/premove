"""Human-optimal hint (row G12): the hint arm of each own-game item and its log.

In the human arm, the browser may point the hint at a move Maia-2 proposes at the user's
rating and Stockfish confirms within 50 cp. The engine arm keeps the solution. The arm hangs
on the user and the item, so a re-test keeps it. The browser falls back to the engine hint
when Maia-2 is off, unavailable, slow or the device fails the gate. Both arms log.
"""

import hashlib
from typing import Any
from uuid import UUID

from premove.sessions.schemas import AttemptBody, HintArm, TodayItem, TodaySession

EVENT = "human_hint"
"""The `events` name of one own-game attempt with its hint arm and source."""


def hint_arm(user_id: UUID, item_id: UUID) -> HintArm:
    """The item's arm for this user. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"g12/{user_id}/{item_id}".encode()).digest()
    return "human" if digest[0] % 2 == 0 else "engine"


def has_arm(item: TodayItem) -> bool:
    """Own-game items get an arm. A which-blunder pick has no move to hint."""
    return item.source == "user_game" and item.kind != "which_blunder"


def needs_rating(session: TodaySession, user_id: UUID) -> bool:
    """True when an item is in the human arm, so the route reads the user's rating."""
    return any(has_arm(i) and hint_arm(user_id, i.item_id) == "human" for i in session.items)


def with_hint[S: TodaySession](session: S, user_id: UUID, rating: float | None) -> S:
    """A copy of the session with the arm on each own-game item.

    Human-arm items also carry the rounded rating. Other items keep None.
    """
    items = []
    for item in session.items:
        if has_arm(item):
            arm = hint_arm(user_id, item.item_id)
            elo = round(rating) if arm == "human" and rating is not None else None
            item = item.model_copy(update={"hint_arm": arm, "hint_elo": elo})
        items.append(item)
    return session.model_copy(update={"items": items})


def hint_props(arm: HintArm, session_id: UUID, body: AttemptBody) -> dict[str, Any]:
    """The event props. `arm` is the server's. The source and fallback are the browser's."""
    sent = body.human_hint
    return {
        "session_id": str(session_id),
        "item_id": str(body.item_id),
        "arm": arm,
        "source": sent.source if sent else None,
        "fallback": sent.fallback if sent else None,
        "hints_used": body.hints_used,
        "skipped": body.skipped,
    }
