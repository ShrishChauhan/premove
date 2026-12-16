"""The D14 rule: when to ask the user to stop the reminder. Pure, no database."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from premove.push.fade import EARLY, FADE_DAYS, cue_instant, early_day, fade_due

ZONE = "Asia/Kolkata"
CUE = time(19, 30)
TODAY = date(2026, 12, 16)


def local(day: date, hour: int, minute: int = 0, zone: str = ZONE) -> datetime:
    """A start at a local wall time, as the UTC instant the database stores."""
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZoneInfo(zone)).astimezone(
        UTC
    )


def run(days: int, end: date = TODAY, hour: int = 19, minute: int = 0) -> list[datetime]:
    """One start per local day for `days` days ending `end`."""
    return [local(end - timedelta(days=i), hour, minute) for i in range(days)]


def test_the_rule_is_five_days_and_one_hour() -> None:
    assert FADE_DAYS == 5
    assert EARLY == timedelta(hours=1)


def test_cue_instant_is_local_wall_time() -> None:
    assert cue_instant(TODAY, CUE, ZONE) == datetime(2026, 12, 16, 14, 0, tzinfo=UTC)


def test_five_early_days_ask() -> None:
    assert fade_due(run(5), CUE, ZONE, TODAY, None)


def test_four_early_days_do_not_ask() -> None:
    assert not fade_due(run(4), CUE, ZONE, TODAY, None)


def test_the_run_must_end_today() -> None:
    assert not fade_due(run(5, end=TODAY - timedelta(days=1)), CUE, ZONE, TODAY, None)


def test_a_gap_day_breaks_the_run() -> None:
    starts = [s for s in run(6) if s.date() != (TODAY - timedelta(days=2))]
    assert not fade_due(starts, CUE, ZONE, TODAY, None)


def test_a_start_at_the_cue_is_not_before_the_reminder() -> None:
    assert not early_day(TODAY, [local(TODAY, 19, 30)], CUE, ZONE)
    assert not early_day(TODAY, [local(TODAY, 20, 0)], CUE, ZONE)


def test_the_hour_before_the_cue_counts() -> None:
    assert early_day(TODAY, [local(TODAY, 18, 30)], CUE, ZONE)
    assert early_day(TODAY, [local(TODAY, 19, 29)], CUE, ZONE)


def test_more_than_an_hour_early_does_not_count() -> None:
    assert not early_day(TODAY, [local(TODAY, 18, 29)], CUE, ZONE)


def test_one_early_start_is_enough_on_a_day() -> None:
    starts = [local(TODAY, 9, 0), local(TODAY, 19, 0), local(TODAY, 21, 0)]
    assert early_day(TODAY, starts, CUE, ZONE)


def test_the_hour_can_cross_local_midnight() -> None:
    cue = time(0, 20)
    # 23:40 on the 15th is 40 minutes before the cue of the 16th.
    assert early_day(TODAY, [local(TODAY - timedelta(days=1), 23, 40)], cue, ZONE)
    assert not early_day(TODAY, [local(TODAY, 23, 40)], cue, ZONE)


def test_daylight_saving_change_keeps_the_local_cue() -> None:
    zone = "America/New_York"
    # Clocks go forward on 8 March 2026. The cue stays 19:00 local on both sides.
    end = date(2026, 3, 10)
    starts = [local(end - timedelta(days=i), 18, 30, zone) for i in range(5)]
    assert fade_due(starts, time(19, 0), zone, end, None)
    assert cue_instant(date(2026, 3, 7), time(19, 0), zone) == datetime(
        2026, 3, 8, 0, 0, tzinfo=UTC
    )
    assert cue_instant(end, time(19, 0), zone) == datetime(2026, 3, 10, 23, 0, tzinfo=UTC)


def test_the_user_timezone_picks_the_day() -> None:
    # 19:00 in Kolkata is 13:30 UTC, 6 hours before a 19:30 cue read in UTC.
    assert fade_due(run(5), CUE, ZONE, TODAY, None)
    assert not fade_due(run(5), CUE, "UTC", TODAY, None)


def test_only_starts_after_the_last_choice_count() -> None:
    starts = run(5)
    keep = local(TODAY - timedelta(days=2), 12, 0)
    assert not fade_due(starts, CUE, ZONE, TODAY, keep)
    assert fade_due(starts, CUE, ZONE, TODAY, local(TODAY - timedelta(days=5), 12, 0))
