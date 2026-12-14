"""The weekly knight journey (design row D4): hops this week, weeks kept, the fresh start.

`week_rhythm` holds the rules as a pure function. `load_week` reads its inputs.
"""

from collections import Counter
from collections.abc import Iterable
from datetime import date, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import TrainingSession as Session
from premove.db.models import TrainingSettings, User
from premove.sessions.schemas import WeekRhythm
from premove.sessions.today import SetupMissing, local_day


def monday(day: date) -> date:
    """The Monday of the week that holds `day`."""
    return day - timedelta(days=day.weekday())


def week_rhythm(
    completed: Iterable[datetime], timezone: str, now: datetime, target: int
) -> WeekRhythm:
    """The user's week at `now`.

    Args:
        completed: When each of the user's sessions was completed, with a timezone.
        timezone: The user's timezone. It decides each session's local week.
        now: The current instant, with a timezone.
        target: The user's weekly target.
    """
    this_week = monday(local_day(timezone, now))
    hops = Counter(monday(local_day(timezone, at)) for at in completed)
    past = [start for start in hops if start <= this_week]
    this_week_hops = hops[this_week]
    last_week_short = hops[this_week - timedelta(weeks=1)] < target
    trained_before = any(start < this_week for start in past)
    return WeekRhythm(
        week_start=this_week,
        hops=this_week_hops,
        target=target,
        weeks_kept=sum(1 for start in past if hops[start] >= target),
        fresh_start=last_week_short and trained_before and this_week_hops == 0,
    )


async def load_week(conn: AsyncConnection, user_id: UUID, now: datetime) -> WeekRhythm:
    """Reads the user's timezone, target and completed sessions, then applies `week_rhythm`.

    Raises:
        SetupMissing: The user has no training settings.
    """
    settings = (
        await conn.execute(
            select(User.timezone, TrainingSettings.weekly_target)
            .outerjoin(TrainingSettings, TrainingSettings.user_id == User.id)
            .where(User.id == user_id)
        )
    ).one_or_none()
    if settings is None or settings.weekly_target is None:
        raise SetupMissing("Setup not done")
    completed = await conn.scalars(
        select(Session.completed_at).where(
            Session.user_id == user_id, Session.completed_at.is_not(None)
        )
    )
    return week_rhythm(
        (at for at in completed if at is not None),
        settings.timezone,
        now,
        settings.weekly_target,
    )
