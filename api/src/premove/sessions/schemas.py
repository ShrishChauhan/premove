"""Request and response bodies of the session routes."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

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


MAX_ITEM_MS = 3_600_000
"""One hour. The item clock has no limit, but a longer time is a tab left open."""


class AttemptBody(BaseModel):
    """The result of one item, sent when the item ends (solved or skipped).

    `correct` means the user solved the item with no wrong move and no hint, as Lichess
    counts a hint as a failure. A skip is never correct.
    """

    item_id: UUID
    correct: bool
    # Hint steps shown, 0 to 3, kept as recorded.
    hints_used: int = Field(ge=0, le=3)
    # The item clock, in milliseconds.
    time_ms: int = Field(ge=0, le=MAX_ITEM_MS)
    skipped: bool = False

    @model_validator(mode="after")
    def _correct_means_unaided(self) -> "AttemptBody":
        if self.correct and self.skipped:
            raise ValueError("A skipped item cannot be correct.")
        if self.correct and self.hints_used > 0:
            raise ValueError("An item solved with a hint cannot be correct.")
        return self


class SessionStatus(BaseModel):
    """Answer of the start, attempts and complete routes: the session's status after the call."""

    session_id: UUID
    status: Literal["started", "completed"]
