"""Play it out (row G16, c9 shape E): the slide item's arm, the rating and the log.

After a slide item, the browser may offer the user 8 moves from the slide start against
Maia-2 at their rating plus 200. Stockfish in the browser scores the start and the end. The
arm hangs on the user and the item, so a re-test keeps it. Both arms log the step's outcome.
"""

import hashlib
from collections.abc import Collection
from typing import Any
from uuid import UUID

from premove.sessions.schemas import PlayArm, PlayItOutSent, PlayOut, TodaySession

EVENT = "play_it_out"
"""The `events` name of one slide item attempt with its play-it-out arm and outcome."""


def play_arm(user_id: UUID, item_id: UUID) -> PlayArm:
    """The item's arm for this user. SHA-256 gives the same arm in every process."""
    digest = hashlib.sha256(f"g16/{user_id}/{item_id}".encode()).digest()
    return "play" if digest[0] % 2 == 0 else "control"


def mark_slides[S: TodaySession](session: S, user_id: UUID, slide_ids: Collection[UUID]) -> S:
    """A copy of the session with the arm on each slide item. The close item keeps None."""
    items = [
        item.model_copy(update={"play_out": PlayOut(arm=play_arm(user_id, item.item_id))})
        if item.item_id in slide_ids and item.role != "close"
        else item
        for item in session.items
    ]
    return session.model_copy(update={"items": items})


def needs_rating(session: TodaySession) -> bool:
    """True when an item has a play-it-out arm, so the route reads the user's rating."""
    return any(item.play_out is not None for item in session.items)


def with_rating[S: TodaySession](session: S, rating: float | None) -> S:
    """A copy of the session with the rounded rating on each play-it-out arm."""
    elo = None if rating is None else round(rating)
    items = [
        item.model_copy(update={"play_out": item.play_out.model_copy(update={"elo": elo})})
        if item.play_out is not None
        else item
        for item in session.items
    ]
    return session.model_copy(update={"items": items})


def play_props(
    arm: PlayArm, session_id: UUID, item_id: UUID, sent: PlayItOutSent
) -> dict[str, Any]:
    """The event props. `arm` is the server's. The outcome and scores are the browser's."""
    return {
        "session_id": str(session_id),
        "item_id": str(item_id),
        "arm": arm,
        "outcome": sent.outcome,
        "moves": sent.moves,
        "start_win": sent.start_win,
        "end_win": sent.end_win,
        "best_win": sent.best_win,
    }
