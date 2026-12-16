from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from conftest import MemoryTodayCache
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_cue_reminder import receipt
from test_sessions_today import add_puzzles
from test_sync import savepoints

from premove.focus.receipt import Receipt
from premove.profile.training_settings import check_timezone, known_timezones
from premove.push import cues, reminder
from premove.push.cues import (
    Due,
    Prewarm,
    claim,
    due_prewarms,
    due_reminders,
    prewarm,
    send_reminder,
    tick_of,
    unreadable_zones,
)
from premove.push.sender import SendResult, Subscription

pytestmark = pytest.mark.anyio

DAY = date(2026, 11, 24)
PLAIN = {"title": "Premove", "body": "Today's session is ready", "url": "/session"}
DRAW = reminder.cue_arm


@pytest.fixture(autouse=True)
def arm(monkeypatch: pytest.MonkeyPatch) -> dict[str, reminder.Arm]:
    """Every cue day draws `send` unless a test sets another arm."""
    drawn: dict[str, reminder.Arm] = {"arm": "send"}
    monkeypatch.setattr(reminder, "cue_arm", lambda _user, _day: drawn["arm"])
    return drawn


def utc(hour: int, minute: int = 0, day: date = DAY) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)


class FakePusher:
    """A `Pusher` that records each send and answers with `result`."""

    def __init__(self, result: SendResult = "sent") -> None:
        self.result = result
        self.sent: list[tuple[Subscription, dict[str, str]]] = []

    async def send(self, subscription: Subscription, payload: dict[str, str]) -> SendResult:
        self.sent.append((subscription, payload))
        return self.result


async def add_user(
    db: AsyncConnection,
    timezone: str = "Asia/Kolkata",
    cue: time | None = time(19, 30),
    *,
    subscribed: bool = True,
    active_on: date | None = DAY - timedelta(days=1),
) -> UUID:
    """A user with a cue, one subscription and a started session on `active_on`."""
    user_id: UUID = (
        await db.execute(
            text("INSERT INTO users (timezone) VALUES (:tz) RETURNING id"), {"tz": timezone}
        )
    ).scalar_one()
    if cue is not None:
        await db.execute(
            text(
                "INSERT INTO training_settings (user_id, cue_time, session_minutes, weekly_target)"
                " VALUES (:user_id, :cue, 10, 4)"
            ),
            {"user_id": user_id, "cue": cue},
        )
    if subscribed:
        await add_subscription(db, user_id)
    if active_on is not None:
        await add_session(db, user_id, active_on, "started")
    return user_id


async def add_subscription(db: AsyncConnection, user_id: UUID) -> UUID:
    subscription_id: UUID = (
        await db.execute(
            text(
                "INSERT INTO push_subscriptions (user_id, endpoint, p256dh, auth)"
                " VALUES (:user_id, :endpoint, 'key', 'secret') RETURNING id"
            ),
            {"user_id": user_id, "endpoint": f"https://fcm.googleapis.com/fcm/send/{uuid4()}"},
        )
    ).scalar_one()
    return subscription_id


async def add_session(db: AsyncConnection, user_id: UUID, day: date, status: str) -> None:
    await db.execute(
        text(
            "INSERT INTO sessions (user_id, scheduled_for, status, item_ids, item_roles,"
            " completed_at) VALUES (:user_id, :day, :status, :items, ARRAY['core'], :done)"
        ),
        {
            "user_id": user_id,
            "day": day,
            "status": status,
            "items": [uuid4()],
            "done": utc(12, day=day) if status == "completed" else None,
        },
    )


async def subscription_of(db: AsyncConnection, user_id: UUID) -> UUID:
    result = await db.execute(
        text("SELECT id FROM push_subscriptions WHERE user_id = :id"), {"id": user_id}
    )
    subscription_id: UUID = result.scalar_one()
    return subscription_id


async def due_users(db: AsyncConnection, tick: datetime) -> set[UUID]:
    rows = await db.execute(
        text("SELECT user_id FROM push_subscriptions WHERE id = ANY(:ids)"),
        {"ids": [due.subscription_id for due in await due_reminders(db, tick)]},
    )
    return set(rows.scalars())


async def prewarm_users(db: AsyncConnection, tick: datetime) -> set[UUID]:
    return {p.user_id for p in await due_prewarms(db, tick)}


async def session_days(db: AsyncConnection, user_id: UUID) -> list[date]:
    result = await db.execute(
        text("SELECT scheduled_for FROM sessions WHERE user_id = :id AND status = 'scheduled'"),
        {"id": user_id},
    )
    return list(result.scalars())


# The tick


def test_tick_floors_to_the_quarter_hour_in_utc() -> None:
    assert tick_of(utc(14, 14)) == utc(14)
    assert tick_of(utc(14, 15)) == utc(14, 15)
    assert tick_of(datetime(2026, 11, 24, 14, 29, 59, 999, tzinfo=UTC)) == utc(14, 15)


# R4 and review change 1: the window is (tick - 30 min, tick]


async def test_cue_is_due_in_its_tick_and_the_next_one(db: AsyncConnection) -> None:
    # 19:30 in Kolkata is 14:00 UTC.
    user_id = await add_user(db)

    assert await due_users(db, utc(13, 45)) == set()
    assert await due_users(db, utc(14)) == {user_id}
    # The next tick lists it while it is unclaimed, so one lost tick loses nothing.
    assert await due_users(db, utc(14, 15)) == {user_id}
    # A cue at tick - 30 is out.
    assert await due_users(db, utc(14, 30)) == set()


async def test_cue_between_ticks_is_due_in_the_two_ticks_after_it(db: AsyncConnection) -> None:
    # 19:31 in Kolkata is 14:01 UTC.
    user_id = await add_user(db, cue=time(19, 31))

    assert await due_users(db, utc(14)) == set()
    assert await due_users(db, utc(14, 15)) == {user_id}
    # 14:01 lies in (tick - 30, tick - 15] of the 14:30 tick.
    assert await due_users(db, utc(14, 30)) == {user_id}
    assert await due_users(db, utc(14, 45)) == set()


async def test_a_claimed_cue_is_not_listed_in_the_next_tick(db: AsyncConnection) -> None:
    await add_user(db)
    [due] = await due_reminders(db, utc(14))

    assert await send_reminder(savepoints(db), FakePusher(), due.subscription_id, due.local_day)

    assert await due_users(db, utc(14, 15)) == set()


async def test_a_missed_tick_sends_in_the_next_one(db: AsyncConnection) -> None:
    user_id = await add_user(db)
    pusher = FakePusher()

    # The 14:00 tick never ran.
    [due] = await due_reminders(db, utc(14, 15))
    result = await send_reminder(savepoints(db), pusher, due.subscription_id, due.local_day)

    assert result == "sent"
    assert due == Due(await subscription_of(db, user_id), date(2026, 11, 24))
    assert len(pusher.sent) == 1


async def test_cue_at_local_midnight_takes_the_day_of_the_cue(db: AsyncConnection) -> None:
    # Tick 18:30 UTC on DAY is 00:00 on DAY + 1 in Kolkata.
    midnight = await add_user(db, cue=time(0, 0))
    late = await add_user(db, cue=time(23, 59))
    reminders = await due_reminders(db, utc(18, 30))

    days = {due.subscription_id: due.local_day for due in reminders}

    assert days == {
        await subscription_of(db, midnight): DAY + timedelta(days=1),
        await subscription_of(db, late): DAY,
    }


async def test_cue_follows_daylight_saving_time(db: AsyncConnection) -> None:
    spring, autumn = date(2026, 3, 29), date(2026, 10, 25)
    user_id = await add_user(db, "Europe/Berlin", time(9, 0), active_on=spring)

    # 09:00 CEST is 07:00 UTC.
    assert await due_users(db, utc(7, day=spring)) == {user_id}
    assert await due_users(db, utc(8, day=spring)) == set()
    # 09:00 CET is 08:00 UTC. The 14-day rule needs a recent session.
    await add_session(db, user_id, autumn - timedelta(days=1), "started")
    assert await due_users(db, utc(7, 45, day=autumn)) == set()
    assert await due_users(db, utc(8, day=autumn)) == {user_id}


async def test_cue_in_the_spring_forward_gap_still_sends_once(db: AsyncConnection) -> None:
    # 02:30 does not exist in Berlin on 2026-03-29. Postgres still maps it to one instant.
    spring = date(2026, 3, 29)
    user_id = await add_user(db, "Europe/Berlin", time(2, 30), active_on=spring)
    ticks = [utc(0, day=spring) + n * timedelta(minutes=15) for n in range(96)]

    listed = [tick for tick in ticks if user_id in await due_users(db, tick)]

    # Two ticks list it until the claim. The cue day is the gap day.
    assert len(listed) == 2
    [due] = await due_reminders(db, listed[0])
    assert due.local_day == spring


async def test_completed_session_today_means_no_reminder(db: AsyncConnection) -> None:
    await add_user(db)
    done = await add_user(db)
    await add_session(db, done, DAY, "completed")

    assert done not in await due_users(db, utc(14))
    assert len(await due_reminders(db, utc(14))) == 1


# The claim and the send (R5)


async def test_a_reminder_turned_off_is_not_due_and_back_on_is(db: AsyncConnection) -> None:
    user_id = await add_user(db)
    choice = text(
        "INSERT INTO reminder_choices (user_id, choice, source, chosen_at)"
        " VALUES (:user_id, :choice, :source, :at)"
    )
    await db.execute(choice, {"user_id": user_id, "choice": "off", "source": "fade", "at": utc(9)})
    # A later keep does not turn it back on.
    await db.execute(
        choice, {"user_id": user_id, "choice": "keep", "source": "fade", "at": utc(10)}
    )

    assert await due_users(db, utc(14)) == set()
    assert await prewarm_users(db, utc(13, 30)) == {user_id}

    await db.execute(
        choice, {"user_id": user_id, "choice": "on", "source": "control", "at": utc(11)}
    )

    assert await due_users(db, utc(14)) == {user_id}


async def test_claim_once_per_local_day(db: AsyncConnection) -> None:
    subscription_id = await subscription_of(db, await add_user(db))

    assert await claim(db, subscription_id, DAY)
    assert not await claim(db, subscription_id, DAY)
    assert await claim(db, subscription_id, DAY + timedelta(days=1))


async def test_send_reminder_twice_sends_once(db: AsyncConnection) -> None:
    subscription_id = await subscription_of(db, await add_user(db))
    pusher = FakePusher()

    first = await send_reminder(savepoints(db), pusher, subscription_id, DAY)
    second = await send_reminder(savepoints(db), pusher, subscription_id, DAY)

    assert (first, second) == ("sent", None)
    [(subscription, payload)] = pusher.sent
    assert subscription.id == subscription_id
    assert subscription.endpoint.startswith("https://fcm.googleapis.com/")
    assert payload == PLAIN


async def test_gone_deletes_the_subscription(db: AsyncConnection) -> None:
    subscription_id = await subscription_of(db, await add_user(db))

    assert await send_reminder(savepoints(db), FakePusher("gone"), subscription_id, DAY) == "gone"

    count = await db.execute(text("SELECT count(*) FROM push_subscriptions"))
    assert count.scalar_one() == 0


async def test_failed_keeps_the_subscription_and_its_claim(db: AsyncConnection) -> None:
    subscription_id = await subscription_of(db, await add_user(db))

    result = await send_reminder(savepoints(db), FakePusher("failed"), subscription_id, DAY)

    assert result == "failed"
    day = await db.execute(text("SELECT last_cue_on FROM push_subscriptions"))
    assert day.scalar_one() == DAY


async def test_send_reminder_for_a_deleted_row_is_none(db: AsyncConnection) -> None:
    pusher = FakePusher()

    assert await send_reminder(savepoints(db), pusher, uuid4(), DAY) is None
    assert pusher.sent == []


# Prewarm window: cue in [tick + 30, tick + 45)


async def test_prewarm_lists_cues_30_to_45_minutes_ahead(db: AsyncConnection) -> None:
    # Cue 19:30 IST is 14:00 UTC.
    user_id = await add_user(db)

    assert await due_prewarms(db, utc(13, 30)) == [Prewarm(user_id, utc(14))]
    assert await prewarm_users(db, utc(13, 15)) == set()
    assert await prewarm_users(db, utc(13, 45)) == set()


async def test_prewarm_skips_users_without_settings_or_subscription(db: AsyncConnection) -> None:
    await add_user(db, cue=None)
    await add_user(db, subscribed=False)

    assert await due_prewarms(db, utc(13, 30)) == []
    assert await due_reminders(db, utc(14)) == []


# R6: active means a started or completed session in the last 14 local days


@pytest.mark.parametrize(("days_ago", "active"), [(14, True), (15, False)])
async def test_active_means_a_session_in_the_last_14_days(
    db: AsyncConnection, days_ago: int, active: bool
) -> None:
    user_id = await add_user(db, active_on=DAY - timedelta(days=days_ago))

    assert (user_id in await due_users(db, utc(14))) is active
    assert (user_id in await prewarm_users(db, utc(13, 30))) is active


async def test_a_first_completed_session_makes_the_next_day_due(db: AsyncConnection) -> None:
    user_id = await add_user(db, active_on=None)
    await add_session(db, user_id, DAY, "completed")
    tomorrow = DAY + timedelta(days=1)

    assert await due_users(db, utc(14, day=tomorrow)) == {user_id}
    assert await prewarm_users(db, utc(13, 30, day=tomorrow)) == {user_id}


async def test_a_prewarmed_row_does_not_make_a_user_active(db: AsyncConnection) -> None:
    user_id = await add_user(db, active_on=None)
    await add_session(db, user_id, DAY - timedelta(days=3), "scheduled")

    assert await due_users(db, utc(14)) == set()
    assert await prewarm_users(db, utc(13, 30)) == set()


# A converted guest session counts as a completed session (D3 follow-up, decision 2)


async def add_guest_session(db: AsyncConnection, user_id: UUID, day: date) -> None:
    upload_id = (
        await db.execute(
            text(
                "INSERT INTO guest_uploads (user_id, client_id, report)"
                " VALUES (:user_id, :client_id, '{}') RETURNING id"
            ),
            {"user_id": user_id, "client_id": uuid4()},
        )
    ).scalar_one()
    await db.execute(
        text(
            "INSERT INTO sessions (user_id, scheduled_for, status, item_ids, item_roles,"
            " completed_at, guest_upload_id)"
            " VALUES (:user_id, :day, 'completed', :items, ARRAY['core'], :done, :upload_id)"
        ),
        {
            "user_id": user_id,
            "day": day,
            "items": [uuid4()],
            "done": utc(12, day=day),
            "upload_id": upload_id,
        },
    )


async def test_a_guest_session_on_the_cue_day_means_no_reminder(db: AsyncConnection) -> None:
    user_id = await add_user(db)
    # The prewarmed daily row stays scheduled next to the guest row.
    await add_session(db, user_id, DAY, "scheduled")
    await add_guest_session(db, user_id, DAY)

    assert await due_users(db, utc(14)) == set()


@pytest.mark.parametrize(("days_ago", "active"), [(14, True), (15, False)])
async def test_a_guest_session_counts_under_the_14_day_rule(
    db: AsyncConnection, days_ago: int, active: bool
) -> None:
    user_id = await add_user(db, active_on=None)
    await add_guest_session(db, user_id, DAY - timedelta(days=days_ago))

    assert (user_id in await due_users(db, utc(14))) is active
    assert (user_id in await prewarm_users(db, utc(13, 30))) is active


# R7b: unreadable zones are skipped and counted


# The postgres:18 image (Debian 13) lacks legacy alias zones such as Asia/Calcutta.
# The API stores the canonical zone instead, so check the names it stores.
async def test_postgres_reads_every_zone_the_api_accepts(db: AsyncConnection) -> None:
    names = sorted({check_timezone(n) for n in known_timezones()})
    result = await db.execute(
        text(
            "SELECT n FROM unnest(CAST(:names AS text[])) AS n"
            " WHERE n NOT IN (SELECT name FROM pg_timezone_names)"
        ),
        {"names": names},
    )
    missing = list(result.scalars())

    assert missing == [], f"Postgres cannot read: {missing}"
    # Each one works in AT TIME ZONE.
    await db.execute(
        text("SELECT now() AT TIME ZONE n FROM unnest(CAST(:names AS text[])) AS n"),
        {"names": names},
    )


async def test_an_unreadable_zone_is_skipped_and_counted(db: AsyncConnection) -> None:
    valid = await add_user(db)
    # The column has no check, so SQL can store any name.
    await add_user(db, "Mars/Olympus")

    assert await due_users(db, utc(14)) == {valid}
    assert await prewarm_users(db, utc(13, 30)) == {valid}
    assert await unreadable_zones(db) == 1


# Prewarm


def entries(cache: MemoryTodayCache) -> dict[UUID, Any]:
    return {user_id: entry.day for user_id, entry in cache.entries.items()}


async def test_prewarm_saves_and_caches_the_session(db: AsyncConnection) -> None:
    user_id = await add_user(db)
    await add_puzzles(db)
    cache = MemoryTodayCache()

    await prewarm(savepoints(db), cache, user_id, utc(14))

    assert await session_days(db, user_id) == [DAY]
    assert entries(cache) == {user_id: DAY}


async def test_prewarm_before_midnight_builds_the_next_local_day(db: AsyncConnection) -> None:
    # A 00:10 cue in Kolkata is 18:40 UTC the day before. The prewarm runs near 23:40 local.
    user_id = await add_user(db, cue=time(0, 10))
    await add_puzzles(db)
    cache = MemoryTodayCache()
    [job] = await due_prewarms(db, utc(18, 0))

    await prewarm(savepoints(db), cache, job.user_id, job.cue_at)

    assert job == Prewarm(user_id, utc(18, 40))
    assert await session_days(db, user_id) == [DAY + timedelta(days=1)]


async def test_prewarm_with_nothing_to_train_saves_nothing(db: AsyncConnection) -> None:
    user_id = await add_user(db)
    cache = MemoryTodayCache()

    await prewarm(savepoints(db), cache, user_id, utc(14))

    assert await session_days(db, user_id) == []
    assert cache.entries == {}


async def test_prewarm_without_setup_raises_nothing(db: AsyncConnection) -> None:
    user_id = await add_user(db, cue=None)
    cache = MemoryTodayCache()

    await prewarm(savepoints(db), cache, user_id, utc(14))

    assert cache.entries == {}


# D7: the random hold, the message and the log


async def logged(db: AsyncConnection) -> list[Any]:
    result = await db.execute(
        text("SELECT user_id, day, arm, message, body, cue_at, opted_out_at FROM cue_reminders")
    )
    return list(result)


async def test_a_hold_day_sends_nothing_and_logs_hold(
    db: AsyncConnection, arm: dict[str, reminder.Arm]
) -> None:
    arm["arm"] = "hold"
    user_id = await add_user(db)
    pusher = FakePusher()
    [due] = await due_reminders(db, utc(14))

    result = await send_reminder(savepoints(db), pusher, due.subscription_id, due.local_day)

    assert result == "held"
    assert pusher.sent == []
    [row] = await logged(db)
    assert (row.user_id, row.day, row.arm, row.message) == (user_id, DAY, "hold", "plain")
    # 19:30 in Kolkata.
    assert row.cue_at == utc(14)
    # The claim stays, so the next tick lists nothing.
    assert await due_users(db, utc(14, 15)) == set()


async def test_a_send_day_logs_send(db: AsyncConnection) -> None:
    user_id = await add_user(db)

    result = await send_reminder(
        savepoints(db), FakePusher(), await subscription_of(db, user_id), DAY
    )

    assert result == "sent"
    [row] = await logged(db)
    assert (row.arm, row.message, row.body) == ("send", "plain", PLAIN["body"])
    assert row.opted_out_at is None


async def test_the_real_draw_is_logged(
    db: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(reminder, "cue_arm", DRAW)
    user_id = await add_user(db)

    result = await send_reminder(
        savepoints(db), FakePusher(), await subscription_of(db, user_id), DAY
    )

    [row] = await logged(db)
    assert row.arm == DRAW(user_id, DAY)
    assert result == ("sent" if row.arm == "send" else "held")


async def test_two_devices_share_one_draw_and_one_text(
    db: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    user_id = await add_user(db)
    second = await add_subscription(db, user_id)
    first = (
        await db.execute(
            text("SELECT id FROM push_subscriptions WHERE user_id = :id AND id <> :second"),
            {"id": user_id, "second": second},
        )
    ).scalar_one()
    pusher = FakePusher()
    await send_reminder(savepoints(db), pusher, first, DAY)
    # A game analyzed between the two jobs does not change the second text.
    fresh = receipt("held", utc(12))
    monkeypatch.setattr(cues, "build_receipt", lambda _moves: fresh)

    await send_reminder(savepoints(db), pusher, second, DAY)

    assert [payload for _, payload in pusher.sent] == [PLAIN, PLAIN]
    assert len(await logged(db)) == 1


@pytest.mark.parametrize("outcome", ["held", "missed"])
async def test_a_fresh_moment_is_named(
    db: AsyncConnection, monkeypatch: pytest.MonkeyPatch, outcome: str
) -> None:
    fresh: Receipt = receipt("held" if outcome == "held" else "missed", utc(2))
    monkeypatch.setattr(cues, "build_receipt", lambda _moves: fresh)
    user_id = await add_user(db)
    pusher = FakePusher()

    await send_reminder(savepoints(db), pusher, await subscription_of(db, user_id), DAY)

    [(_, payload)] = pusher.sent
    assert payload["url"] == "/"
    assert payload["body"].startswith("Move 23 of a recent game")
    assert payload["body"].endswith("Want to look at it?")
    [row] = await logged(db)
    assert (row.message, row.body) == (outcome, payload["body"])


async def test_a_stale_moment_gives_the_plain_text(
    db: AsyncConnection, monkeypatch: pytest.MonkeyPatch
) -> None:
    stale = receipt("held", utc(13, day=DAY - timedelta(days=2)))
    monkeypatch.setattr(cues, "build_receipt", lambda _moves: stale)
    user_id = await add_user(db)
    pusher = FakePusher()

    await send_reminder(savepoints(db), pusher, await subscription_of(db, user_id), DAY)

    assert [payload for _, payload in pusher.sent] == [PLAIN]


async def test_the_last_gone_subscription_logs_an_opt_out(db: AsyncConnection) -> None:
    user_id = await add_user(db)

    await send_reminder(savepoints(db), FakePusher("gone"), await subscription_of(db, user_id), DAY)

    [row] = await logged(db)
    assert row.opted_out_at is not None


async def test_a_gone_device_with_another_left_is_no_opt_out(db: AsyncConnection) -> None:
    user_id = await add_user(db)
    first = await subscription_of(db, user_id)
    await add_subscription(db, user_id)

    await send_reminder(savepoints(db), FakePusher("gone"), first, DAY)

    [row] = await logged(db)
    assert row.opted_out_at is None
