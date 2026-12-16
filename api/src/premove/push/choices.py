"""The reminder on and off state and the fade ask (design row D14).

Each tap logs one `reminder_choices` row. The reminder is on unless the latest `off` or `on`
row is `off`. `keep` answers the fade ask and changes nothing.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.push.fade import FADE_DAYS, fade_due

type Choice = Literal["off", "on", "keep"]
type Source = Literal["fade", "control"]


def latest_state(user_id_sql: str) -> str:
    """SQL for the user's latest `off` or `on` choice, NULL when there is none.

    Args:
        user_id_sql: The SQL expression of the user id, such as `c.user_id`.
    """
    return (
        "(SELECT rc.choice FROM reminder_choices rc"
        f" WHERE rc.user_id = {user_id_sql} AND rc.choice <> 'keep'"
        " ORDER BY rc.chosen_at DESC, rc.id DESC LIMIT 1)"
    )


@dataclass(frozen=True, slots=True)
class ReminderState:
    """The reminder state the end screen shows.

    Attributes:
        on: False after a turn-off.
        ask_to_stop: True when the end screen should offer to stop the reminder.
    """

    on: bool
    ask_to_stop: bool


_USER = text(
    f"SELECT {latest_state(':user_id')} AS state,"
    " (SELECT max(rc.chosen_at) FROM reminder_choices rc WHERE rc.user_id = :user_id) AS last_at,"
    " EXISTS (SELECT 1 FROM push_subscriptions p WHERE p.user_id = :user_id) AS subscribed,"
    " u.timezone, ts.cue_time"
    " FROM users u LEFT JOIN training_settings ts ON ts.user_id = u.id WHERE u.id = :user_id"
)

# A session starts at its first attempt, as in the D7 metric. Guest and card sessions do not count.
_STARTS = text(
    "SELECT min(a.created_at - a.time_ms * interval '1 millisecond') AS started"
    " FROM sessions s JOIN attempts a ON a.session_id = s.id"
    " WHERE s.user_id = :user_id AND s.guest_upload_id IS NULL"
    " AND s.concept_key IS NULL AND s.scheduled_for >= :since"
    " GROUP BY s.id"
)

_INSERT = text(
    "INSERT INTO reminder_choices (user_id, choice, source) VALUES (:user_id, :choice, :source)"
)


async def reminder_state(conn: AsyncConnection, user_id: UUID, now: datetime) -> ReminderState:
    """Read the user's reminder state and whether the fade ask is due at `now`.

    The ask needs the reminder on, a push subscription, a cue time and a readable timezone.
    """
    row = (await conn.execute(_USER, {"user_id": user_id})).one()
    on = row.state != "off"
    if not on or not row.subscribed or row.cue_time is None:
        return ReminderState(on, ask_to_stop=False)
    try:
        today = now.astimezone(ZoneInfo(row.timezone)).date()
    except (ZoneInfoNotFoundError, ValueError):
        return ReminderState(on, ask_to_stop=False)
    # One spare day: a start before midnight can serve a cue just after it.
    since = today - timedelta(days=FADE_DAYS + 1)
    starts = (await conn.execute(_STARTS, {"user_id": user_id, "since": since})).scalars()
    ask = fade_due(starts, row.cue_time, row.timezone, today, row.last_at)
    return ReminderState(on, ask_to_stop=ask)


async def choose(conn: AsyncConnection, user_id: UUID, choice: Choice, source: Source) -> None:
    """Log one tap. An `off` or `on` that matches the current state logs nothing."""
    # Lock the user row, so two taps at once read the state in turn.
    await conn.execute(
        text("SELECT id FROM users WHERE id = :user_id FOR UPDATE"), {"user_id": user_id}
    )
    if choice != "keep":
        state = (
            await conn.execute(text(f"SELECT {latest_state(':user_id')}"), {"user_id": user_id})
        ).scalar_one()
        if (state or "on") == choice:
            return
    await conn.execute(_INSERT, {"user_id": user_id, "choice": choice, "source": source})
