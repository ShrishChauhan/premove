"""The return rule of the hint ladder (design row D6). No database code.

An item the user finished only after the ladder showed the move comes back later in the
week, so the user meets it again without the answer in view.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from premove.sessions.types import SolvedItem, Source

MOVE_STEP = 3
"""The ladder step that shows the move. `attempts.hints_used` stores the step reached."""

RETURN_AFTER_DAYS = 3
"""Days from the step-3 attempt to the return. The next 2 sessions stay free of it."""


@dataclass(frozen=True, slots=True)
class LastAttempt:
    """The user's newest attempt on one item, with the item's position."""

    item_id: UUID
    source: Source
    epd: str
    solution_uci: tuple[str, ...]
    hints_used: int
    skipped: bool
    created_at: datetime


def due_returns(last: Iterable[LastAttempt], day: date) -> tuple[SolvedItem, ...]:
    """Picks the items due to return on `day`.

    An item is due when its newest attempt reached step 3, was not skipped, and is at
    least `RETURN_AFTER_DAYS` old. The day count uses the attempt's UTC date.

    Args:
        last: The newest attempt per item.
        day: The session date, the user's local today.

    Returns:
        The due items, oldest attempt first, ties by item id.
    """
    due = [
        a
        for a in last
        if a.hints_used == MOVE_STEP
        and not a.skipped
        and (day - a.created_at.date()).days >= RETURN_AFTER_DAYS
    ]
    due.sort(key=lambda a: (a.created_at, a.item_id))
    return tuple(SolvedItem(a.item_id, a.source, a.epd, a.solution_uci, a.created_at) for a in due)
