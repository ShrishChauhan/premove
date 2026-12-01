"""The focus store: the home status, the user's timezone, and the agreed focus rows.

Each function runs inside the caller's transaction. The active rule matches
`sessions.store.active_focus`: the newest agreed row that covers the day.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import cast
from uuid import UUID

from sqlalchemy import (
    ColumnElement,
    Date,
    DateTime,
    Select,
    bindparam,
    func,
    insert,
    select,
    true,
)
from sqlalchemy import cast as sql_cast
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import TrainingSettings, User, UserFocus
from premove.focus.proposal import FocusSource
from premove.focus.schemas import FocusActive, FocusStatus
from premove.focus.templates import LABELS
from premove.sessions.today import SetupMissing
from premove.sessions.types import Focus

FOCUS_DAYS = 7
"""A focus covers this many local days, `starts_on` included."""


@dataclass(frozen=True, slots=True)
class FocusRow:
    """One agreed focus."""

    focus: Focus
    source: FocusSource
    starts_on: date
    ends_on: date


async def focus_status(conn: AsyncConnection, user_id: UUID, now: datetime) -> FocusStatus:
    """The home status in one query. No moves load.

    Postgres computes the user's local day from `users.timezone`. The stored timezone is
    a canonical zone that Postgres ships (see `profile.training_settings.zone_links`).

    Args:
        conn: A connection in a transaction.
        user_id: The user.
        now: The current instant, with a timezone.

    Raises:
        SetupMissing: The user has no training settings.
    """
    now_param = bindparam("now", now, type_=DateTime(timezone=True))
    # `timezone(zone, timestamptz)` gives the wall time in `zone`.
    day = sql_cast(func.timezone(User.timezone, now_param), Date)
    active = (
        _covering(UserFocus.user_id == User.id, day)
        .with_only_columns(UserFocus.focus, UserFocus.ends_on)
        .lateral("active")
    )
    statement = (
        select(TrainingSettings.user_id.label("setup"), active.c.focus, active.c.ends_on)
        .select_from(User)
        .outerjoin(TrainingSettings, TrainingSettings.user_id == User.id)
        .outerjoin(active, true())
        .where(User.id == user_id)
    )
    row = (await conn.execute(statement)).one_or_none()
    if row is None or row.setup is None:
        raise SetupMissing("Setup not done")
    if row.focus is None:
        return FocusStatus(due=True, active=None)
    focus = cast(Focus, row.focus)
    return FocusStatus(
        due=False, active=FocusActive(kind=focus, label=LABELS[focus], ends_on=row.ends_on)
    )


async def read_timezone(conn: AsyncConnection, user_id: UUID, *, lock: bool = False) -> str:
    """The user's timezone. With `lock`, the user row stays locked until the commit.

    The lock makes two parallel saves of one user run one after the other.

    Raises:
        SetupMissing: The user has no training settings.
    """
    statement = (
        select(User.timezone, TrainingSettings.user_id.label("setup"))
        .outerjoin(TrainingSettings, TrainingSettings.user_id == User.id)
        .where(User.id == user_id)
    )
    if lock:
        # OF users: the settings side of the outer join cannot be locked.
        statement = statement.with_for_update(of=User)
    row = (await conn.execute(statement)).one_or_none()
    if row is None or row.setup is None:
        raise SetupMissing("Setup not done")
    timezone: str = row.timezone
    return timezone


async def active_row(conn: AsyncConnection, user_id: UUID, day: date) -> FocusRow | None:
    """The focus that covers `day`, or None. `ix_user_focus_user_agreed` serves it."""
    statement = _covering(UserFocus.user_id == user_id, day)
    row = (await conn.execute(statement)).one_or_none()
    if row is None:
        return None
    # The `focus_known` and `source_known` checks keep both values in their literals.
    return FocusRow(
        focus=cast(Focus, row.focus),
        source=cast(FocusSource, row.source),
        starts_on=row.starts_on,
        ends_on=row.ends_on,
    )


async def insert_focus(
    conn: AsyncConnection,
    user_id: UUID,
    focus: Focus,
    source: FocusSource,
    misses: int,
    starts_on: date,
) -> FocusRow:
    """Stores an agreed focus for 7 local days from `starts_on`. `agreed_at` is the DB time."""
    ends_on = starts_on + timedelta(days=FOCUS_DAYS - 1)
    await conn.execute(
        insert(UserFocus).values(
            user_id=user_id,
            focus=focus,
            source=source,
            misses=misses,
            starts_on=starts_on,
            ends_on=ends_on,
        )
    )
    return FocusRow(focus=focus, source=source, starts_on=starts_on, ends_on=ends_on)


def _covering(
    owner: ColumnElement[bool], day: ColumnElement[date] | date
) -> Select[str, str, date, date]:
    """The newest agreed row of `owner` that covers `day`, as one row at most."""
    return (
        select(UserFocus.focus, UserFocus.source, UserFocus.starts_on, UserFocus.ends_on)
        .where(owner, UserFocus.starts_on <= day, UserFocus.ends_on >= day)
        .order_by(UserFocus.agreed_at.desc(), UserFocus.id.desc())
        .limit(1)
    )
