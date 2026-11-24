"""Response bodies of the session routes."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from premove.sessions.types import Role, Source

type StoredKind = Literal["better_move", "which_blunder", "anything_here", "conversion", "puzzle"]
"""The kinds an item row can hold. The close item shows its stored kind."""

type TodayStatus = Literal["scheduled", "started", "completed", "missed", "empty"]
"""A stored session status, or `empty` when the user has nothing to train yet."""


class TodayItem(BaseModel):
    """One item of today's session, in play order."""

    item_id: UUID
    # The close item has role `close`. That marks it as a review of a solved item.
    role: Role
    kind: StoredKind
    source: Source
    epd: str
    solution_uci: list[str]
    themes: list[str]
    # The puzzle rating. None for own-game items.
    rating: int | None


class TodaySession(BaseModel):
    """Answer of `GET /sessions/today`.

    `day` is the user's local date. An empty session has no id and no items.
    """

    day: date
    session_id: UUID | None
    status: TodayStatus
    items: list[TodayItem]


class TodayEntry(TodaySession):
    """Today's session plus the timezone that chose its day. The cache stores this.

    The route answers with the `TodaySession` fields only.
    """

    timezone: str
