"""Reminders that fade (design row D14): when to ask the user to stop the reminder.

The reminder goes out at the first cue tick at or after the cue instant. A session that
starts in the hour before the cue instant has started before the reminder. After
`FADE_DAYS` such local days in a row, ending today, the end screen offers to stop the
reminder. Plan: `plans/d14-fading-reminders.md`.
"""

from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

FADE_DAYS = 5
"""Local days in a row with an early start before the ask."""

EARLY = timedelta(hours=1)
"""How long before the cue an early start may begin."""


def cue_instant(day: date, cue: time, zone: str) -> datetime:
    """The cue of a local day as a UTC instant: the date plus `cue` in the user's zone.

    The same rule as the cue query in `premove.push.cues`, so daylight saving keeps the
    local time.
    """
    return datetime.combine(day, cue, tzinfo=ZoneInfo(zone)).astimezone(UTC)


def early_day(day: date, starts: Iterable[datetime], cue: time, zone: str) -> bool:
    """True when a session start lies in `[cue - EARLY, cue)` of the local day."""
    at = cue_instant(day, cue, zone)
    return any(at - EARLY <= start < at for start in starts)


def fade_due(
    starts: Iterable[datetime], cue: time, zone: str, today: date, since: datetime | None
) -> bool:
    """True when each of the `FADE_DAYS` local days ending `today` is an early day.

    Args:
        starts: Session start instants. A start is the first attempt's start, as in D7.
        cue: The user's cue time.
        zone: The user's IANA timezone.
        today: The user's local day.
        since: The user's latest reminder choice. Only later starts count, so a "Keep it"
            or a turn back on waits for a new run of days.
    """
    counted = [start for start in starts if since is None or start > since]
    return all(
        early_day(today - timedelta(days=back), counted, cue, zone) for back in range(FADE_DAYS)
    )
