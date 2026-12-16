"""Ghost of your past move (design row D11): the arm of each own-game item and its log.

After a correct answer, the ghost arm shows the move the user played in the game as a faint
piece, with the game's date. The none arm shows nothing. The arm hangs on the user and the
item, with a salt apart from D3, so the two trials stay independent.
"""

import hashlib
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from premove.sessions.schemas import GhostArm, TodaySession

EVENT = "ghost_move"
"""The `events` name of one correct attempt on an item with a ghost move."""


def ghost_arm(user_id: UUID, item_id: UUID) -> GhostArm:
    """The item's arm for this user. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"d11/{user_id}/{item_id}".encode()).digest()
    return "ghost" if digest[0] % 2 == 0 else "none"


def has_ghost(source: str, game_move: str | None, solution: Sequence[str]) -> bool:
    """Tells whether the item has a game move to show: an own-game move unlike the answer."""
    return source == "user_game" and game_move is not None and game_move != solution[0]


def with_ghosts[S: TodaySession](session: S, user_id: UUID) -> S:
    """A copy of the session with the ghost cleared on none-arm items."""
    items = [
        item.model_copy(update={"ghost": None})
        if item.ghost is not None and ghost_arm(user_id, item.item_id) == "none"
        else item
        for item in session.items
    ]
    return session.model_copy(update={"items": items})


def ghost_props(arm: GhostArm, session_id: UUID, item_id: UUID) -> dict[str, Any]:
    """The event props. No personal data."""
    return {"session_id": str(session_id), "item_id": str(item_id), "arm": arm}
