"""The daily cue: which reminders and prewarms are due at a tick, and the actions for them.

The worker runs a cue tick every 15 minutes. A tick is `floor(now, 15 min)` in UTC.

- A reminder is due when the user's cue instant lies in `(tick - 30 min, tick]`. Each cue
  is eligible in two ticks, so one lost tick sends at most 30 minutes late. The claim on
  `last_cue_on` stops the second send.
- A prewarm is due when the cue lies in `[tick + 30 min, tick + 45 min)`. A missed one
  costs only a build on open.
- Only active users count: a `started` or `completed` session in the last `ACTIVE_DAYS`
  local days. A prewarmed row stays `scheduled`, so a prewarm alone never keeps a user active.
- A user whose timezone Postgres cannot read is skipped. `unreadable_zones` counts them.
- A user who turned the reminder off (design row D14) gets no reminder. Prewarms go on.

`send_reminder` sends or holds the day's reminder by the D7 draw (`premove.push.reminder`)
and logs both arms in `cue_reminders`.

The cue instant comes from the local date plus `cue_time` in the user's zone, so midnight
and daylight saving changes need no minute math.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import Row, text
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.focus.receipt import build_receipt
from premove.focus.store import receipt_moves
from premove.importer.sync import Connect
from premove.push import reminder
from premove.push.choices import latest_state
from premove.push.reminder import Arm, Message
from premove.push.sender import Pusher, SendResult, Subscription
from premove.sessions.cache import TodayCache
from premove.sessions.today import SetupMissing, today_session

logger = logging.getLogger(__name__)

TICK = timedelta(minutes=15)
REMINDER_WINDOW = timedelta(minutes=30)
PREWARM_LEAD = timedelta(minutes=30)
ACTIVE_DAYS = 14

TITLE = "Premove"

type ReminderResult = SendResult | Literal["held"]

# One row per user and local day near the tick: yesterday, today and tomorrow in the
# user's zone. MATERIALIZED makes Postgres drop unreadable zones before `AT TIME ZONE`
# runs on them, which would fail the whole query.
_CUES = """
WITH readable AS MATERIALIZED (
    SELECT u.id AS user_id, u.timezone, ts.cue_time
    FROM users u
    JOIN training_settings ts ON ts.user_id = u.id
    WHERE u.timezone IN (SELECT name FROM pg_timezone_names)
),
cues AS (
    SELECT r.user_id, d.day, (d.day + r.cue_time) AT TIME ZONE r.timezone AS cue_at
    FROM readable r
    CROSS JOIN LATERAL (
        SELECT CAST(CAST(:tick AS timestamptz) AT TIME ZONE r.timezone AS date) + o AS day
        FROM (VALUES (-1), (0), (1)) AS offsets (o)
    ) d
)
"""

_ACTIVE = f"""
EXISTS (
    SELECT 1 FROM sessions s
    WHERE s.user_id = c.user_id
      AND s.status IN ('started', 'completed')
      AND s.scheduled_for >= c.day - {ACTIVE_DAYS}
)
"""


@dataclass(frozen=True)
class Due:
    """One reminder to send: the subscription and the user's local day of the cue."""

    subscription_id: UUID
    local_day: date


@dataclass(frozen=True)
class Prewarm:
    """One session to build ahead: the user and their cue instant."""

    user_id: UUID
    cue_at: datetime


def tick_of(now: datetime) -> datetime:
    """Floor `now` to the quarter hour in UTC. `now` must carry a timezone."""
    now = now.astimezone(UTC)
    return now.replace(minute=now.minute - now.minute % 15, second=0, microsecond=0)


async def due_reminders(conn: AsyncConnection, tick: datetime) -> list[Due]:
    """Subscriptions whose cue lies in `(tick - 30 min, tick]` and that still need a reminder.

    Skips inactive users, users who turned the reminder off, users who completed the
    session of the cue day, and rows already claimed for that day. A card session (design
    row D10) does not stand in for the day's session.
    """
    statement = text(
        _CUES
        + f"""
SELECT p.id, c.day
FROM cues c
JOIN push_subscriptions p ON p.user_id = c.user_id
WHERE c.cue_at > CAST(:start AS timestamptz)
  AND c.cue_at <= CAST(:tick AS timestamptz)
  AND p.last_cue_on IS DISTINCT FROM c.day
  AND {_ACTIVE}
  AND {latest_state("c.user_id")} IS DISTINCT FROM 'off'
  AND NOT EXISTS (
      SELECT 1 FROM sessions s
      WHERE s.user_id = c.user_id AND s.scheduled_for = c.day AND s.status = 'completed'
        AND s.concept_key IS NULL
  )
ORDER BY p.id
"""
    )
    rows = await conn.execute(statement, {"tick": tick, "start": tick - REMINDER_WINDOW})
    return [Due(row.id, row.day) for row in rows]


async def due_prewarms(conn: AsyncConnection, tick: datetime) -> list[Prewarm]:
    """Active users with a subscription whose cue lies in `[tick + 30 min, tick + 45 min)`."""
    statement = text(
        _CUES
        + f"""
SELECT c.user_id, c.cue_at
FROM cues c
WHERE c.cue_at >= CAST(:start AS timestamptz)
  AND c.cue_at < CAST(:end AS timestamptz)
  AND EXISTS (SELECT 1 FROM push_subscriptions p WHERE p.user_id = c.user_id)
  AND {_ACTIVE}
ORDER BY c.user_id
"""
    )
    start = tick + PREWARM_LEAD
    rows = await conn.execute(statement, {"tick": tick, "start": start, "end": start + TICK})
    return [Prewarm(row.user_id, row.cue_at) for row in rows]


async def unreadable_zones(conn: AsyncConnection) -> int:
    """Count users with a cue whose timezone Postgres cannot read. The cue queries skip them."""
    statement = text(
        "SELECT count(*) FROM users u JOIN training_settings ts ON ts.user_id = u.id"
        " WHERE u.timezone NOT IN (SELECT name FROM pg_timezone_names)"
    )
    return int((await conn.execute(statement)).scalar_one())


async def claim(conn: AsyncConnection, subscription_id: UUID, local_day: date) -> bool:
    """Mark the reminder of `local_day` as taken. True for the first caller only."""
    return await _claim(conn, subscription_id, local_day) is not None


async def send_reminder(
    connect: Connect, pusher: Pusher, subscription_id: UUID, local_day: date
) -> ReminderResult | None:
    """Claim one reminder, draw or read the day's arm, then send or hold it.

    The claim commits in its own transaction before the send. A failed send is not
    retried that day. A `gone` result deletes the row. When that leaves the user with no
    subscription, the day's log row records the opt-out.

    Args:
        connect: Opens a connection in its own transaction (`engine.begin` in production).
        pusher: Sends the message.
        subscription_id: The row to send to.
        local_day: The user's local day of the cue.

    Returns:
        `held` on a hold day, else the send result. None when the row is already
        claimed for the day or gone.
    """
    async with connect() as conn:
        claimed = await _claim(conn, subscription_id, local_day)
    if claimed is None:
        return None
    subscription, user_id = claimed
    async with connect() as conn:
        arm, message = await day_reminder(conn, user_id, local_day)
    if arm == "hold":
        return "held"
    payload = {"title": TITLE, "body": message.body, "url": message.url}
    result = await pusher.send(subscription, payload)
    if result == "gone":
        async with connect() as conn:
            await conn.execute(
                text("DELETE FROM push_subscriptions WHERE id = :id"), {"id": subscription_id}
            )
            await conn.execute(_OPT_OUT, {"user_id": user_id, "day": local_day})
    return result


async def day_reminder(
    conn: AsyncConnection, user_id: UUID, local_day: date
) -> tuple[Arm, Message]:
    """The arm and message of the user's cue day. The first call draws and logs them.

    Parallel jobs for several devices insert one row (`ON CONFLICT DO NOTHING`) and all
    read it back, so every device sends the same text.
    """
    row = await _day_row(conn, user_id, local_day)
    if row is None:
        cue_at = (await conn.execute(_CUE_AT, {"user_id": user_id, "day": local_day})).scalar_one()
        message = reminder.reminder_message(
            build_receipt(await receipt_moves(conn, user_id)), cue_at
        )
        await conn.execute(
            _LOG,
            {
                "user_id": user_id,
                "day": local_day,
                "arm": reminder.cue_arm(user_id, local_day),
                "message": message.kind,
                "body": message.body,
                "cue_at": cue_at,
            },
        )
        row = await _day_row(conn, user_id, local_day)
    assert row is not None
    url = reminder.PLAIN.url if row.message == "plain" else reminder.MOMENT_URL
    return row.arm, Message(row.message, row.body, url)


async def prewarm(
    connect: Connect, cache: TodayCache, user_id: UUID, cue_at: datetime, slides: bool = False
) -> None:
    """Build and cache the session of the cue's local day, so the first open is fast.

    `cue_at` picks the day, so a prewarm at 23:40 for a 00:10 cue builds the next day.
    The cache entry is stored after the commit. A user with nothing to train or no setup
    gets nothing. `slides` is the `slide_items_enabled` flag.
    """
    try:
        async with connect() as conn:
            entry = await today_session(conn, user_id, cue_at, slides)
    except SetupMissing:
        logger.info("prewarm skipped: user %s has no setup", user_id)
        return
    if entry.status != "empty":
        await cache.put(user_id, entry)


async def _claim(
    conn: AsyncConnection, subscription_id: UUID, local_day: date
) -> tuple[Subscription, UUID] | None:
    statement = text(
        "UPDATE push_subscriptions SET last_cue_on = :day"
        " WHERE id = :id AND last_cue_on IS DISTINCT FROM :day"
        " RETURNING id, user_id, endpoint, p256dh, auth"
    )
    row = (await conn.execute(statement, {"id": subscription_id, "day": local_day})).one_or_none()
    if row is None:
        return None
    return Subscription(row.id, row.endpoint, row.p256dh, row.auth), row.user_id


async def _day_row(conn: AsyncConnection, user_id: UUID, local_day: date) -> Row[Any] | None:
    statement = text(
        "SELECT arm, message, body FROM cue_reminders WHERE user_id = :user_id AND day = :day"
    )
    return (await conn.execute(statement, {"user_id": user_id, "day": local_day})).one_or_none()


# The cue instant of the day, as `_CUES` computes it.
_CUE_AT = text(
    "SELECT (CAST(:day AS date) + ts.cue_time) AT TIME ZONE u.timezone"
    " FROM users u JOIN training_settings ts ON ts.user_id = u.id WHERE u.id = :user_id"
)

_LOG = text(
    "INSERT INTO cue_reminders (user_id, day, arm, message, body, cue_at)"
    " VALUES (:user_id, :day, :arm, :message, :body, :cue_at)"
    " ON CONFLICT (user_id, day) DO NOTHING"
)

# A send day whose last subscription went away. Hold days never send, so they never see it.
_OPT_OUT = text(
    "UPDATE cue_reminders SET opted_out_at = now()"
    " WHERE user_id = :user_id AND day = :day AND arm = 'send' AND opted_out_at IS NULL"
    " AND NOT EXISTS (SELECT 1 FROM push_subscriptions p WHERE p.user_id = :user_id)"
)
