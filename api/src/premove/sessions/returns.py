"""The return rules of the hint ladder (design row D6) and How sure? (D20). No database code.

An item the user finished only after the ladder showed the move comes back later in the
week, so the user meets it again without the answer in view. A sure miss comes back a week
later. A guessed solve comes back after 2 days, so a lucky guess gets checked soon.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID

from premove.sessions.schemas import Confidence
from premove.sessions.types import SolvedItem, Source

MOVE_STEP = 3
"""The ladder step that shows the move. `attempts.hints_used` stores the step reached."""

RETURN_AFTER_DAYS = 3
"""Days from the step-3 attempt to the return. The next 2 sessions stay free of it."""

SURE_MISS_DAYS = 7
"""Days from a sure miss to its return (D20). About a week."""

GUESS_RIGHT_DAYS = 2
"""Days from a guessed solve to its return (D20). Sooner than any other return."""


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
    correct: bool = False
    confidence: Confidence | None = None


def return_after(attempt: LastAttempt) -> int | None:
    """Days from the attempt to the item's return, or None when it does not return.

    A sure miss waits a week, even at hint step 3. A guessed solve waits 2 days. Then the
    D6 step-3 rule applies. A skip never returns.
    """
    if attempt.skipped:
        return None
    if attempt.confidence == "sure" and not attempt.correct:
        return SURE_MISS_DAYS
    if attempt.confidence == "guess" and attempt.correct:
        return GUESS_RIGHT_DAYS
    return RETURN_AFTER_DAYS if attempt.hints_used == MOVE_STEP else None


def due_returns(last: Iterable[LastAttempt], day: date) -> tuple[SolvedItem, ...]:
    """Picks the items due to return on `day`.

    An item is due when `return_after` gives a wait and its newest attempt is at least that
    many days old. The day count uses the attempt's UTC date.

    Args:
        last: The newest attempt per item.
        day: The session date, the user's local today.

    Returns:
        The due items, earliest due day first, then oldest attempt, ties by item id.
    """
    due: list[tuple[date, LastAttempt]] = []
    for a in last:
        wait = return_after(a)
        if wait is not None and a.created_at.date() + timedelta(days=wait) <= day:
            due.append((a.created_at.date() + timedelta(days=wait), a))
    due.sort(key=lambda d: (d[0], d[1].created_at, d[1].item_id))
    return tuple(
        SolvedItem(a.item_id, a.source, a.epd, a.solution_uci, a.created_at) for _, a in due
    )
