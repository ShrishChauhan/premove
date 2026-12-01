import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

import pytest
from taskiq import AsyncTaskiqTask, InMemoryBroker
from taskiq.kicker import AsyncKicker
from taskiq.schedule_sources import LabelScheduleSource

from premove.jobs.names import CUE_TICK, NIGHTLY_SYNC, PING, PREWARM_SESSION, SEND_REMINDER
from premove.push.cues import Due, Prewarm
from premove_workers import tasks
from premove_workers.tasks import CUE_TICK_CRON, NIGHTLY_SYNC_CRON, cue_tick, ping, register

USER = UUID("0190a000-0000-7000-8000-00000000000a")
SUBSCRIPTIONS = [UUID(f"0190a000-0000-7000-8000-00000000000{n}") for n in (1, 2)]
CUE_AT = datetime(2026, 11, 24, 14, 30, tzinfo=UTC)
DAY = date(2026, 11, 24)


@pytest.mark.anyio
async def test_ping_returns_pong_on_in_memory_broker() -> None:
    broker = InMemoryBroker()
    broker.register_task(ping, task_name=PING)
    await broker.startup()
    try:
        # Kick by name, the same way the API does.
        task: AsyncTaskiqTask[str] = await AsyncKicker(
            task_name=PING, broker=broker, labels={}
        ).kiq()
        result = await task.wait_result(timeout=2)
    finally:
        await broker.shutdown()

    assert result.return_value == "pong"


def test_register_adds_every_task() -> None:
    broker = InMemoryBroker()

    register(broker)

    assert set(broker.get_all_tasks()) == {
        PING,
        NIGHTLY_SYNC,
        CUE_TICK,
        PREWARM_SESSION,
        SEND_REMINDER,
    }


@pytest.mark.anyio
async def test_only_the_sync_and_the_cue_tick_are_scheduled() -> None:
    broker = InMemoryBroker()
    register(broker)

    source = LabelScheduleSource(broker)
    # The scheduler calls startup first. It reads the labels.
    await source.startup()
    schedules = await source.get_schedules()

    assert sorted((s.task_name, s.cron) for s in schedules) == [
        (CUE_TICK, CUE_TICK_CRON),
        (NIGHTLY_SYNC, NIGHTLY_SYNC_CRON),
    ]
    assert NIGHTLY_SYNC_CRON == "0 2 * * *"
    assert CUE_TICK_CRON == "*/15 * * * *"


class FakeResources:
    """Stands in for `WorkerResources`. The connection is never used by the fake queries."""

    push_enabled = False

    @asynccontextmanager
    async def connect(self) -> AsyncIterator[Any]:
        yield object()


@pytest.fixture
def due(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[Any]]:
    """Fake cue queries. Tests fill the lists."""
    rows: dict[str, list[Any]] = {"prewarms": [], "reminders": []}

    async def prewarms(_conn: Any, _tick: datetime) -> list[Prewarm]:
        return rows["prewarms"]

    async def reminders(_conn: Any, _tick: datetime) -> list[Due]:
        return rows["reminders"]

    async def unreadable(_conn: Any) -> int:
        return 0

    monkeypatch.setattr(tasks, "resources", FakeResources())
    monkeypatch.setattr(tasks, "due_prewarms", prewarms)
    monkeypatch.setattr(tasks, "due_reminders", reminders)
    monkeypatch.setattr(tasks, "unreadable_zones", unreadable)
    return rows


async def run_tick(broker: InMemoryBroker) -> tuple[dict[str, int], list[tuple[str, Any]]]:
    """Run `cue_tick` on `broker`. Return its counts and the jobs it kicked."""
    kicked: list[tuple[str, Any]] = []

    async def record_prewarm(user_id: str, cue_at: str) -> None:
        kicked.append((PREWARM_SESSION, (user_id, cue_at)))

    async def record_reminder(subscription_id: str, local_day: str) -> None:
        kicked.append((SEND_REMINDER, (subscription_id, local_day)))

    broker.register_task(cue_tick, task_name=CUE_TICK)
    broker.register_task(record_prewarm, task_name=PREWARM_SESSION)
    broker.register_task(record_reminder, task_name=SEND_REMINDER)
    await broker.startup()
    try:
        task: AsyncTaskiqTask[dict[str, int]] = await AsyncKicker(
            task_name=CUE_TICK, broker=broker, labels={}
        ).kiq()
        result = await task.wait_result(timeout=2)
        await broker.wait_all()
    finally:
        await broker.shutdown()
    assert not result.is_err, result.error
    return result.return_value, kicked


@pytest.mark.anyio
async def test_cue_tick_kicks_one_job_per_due_row(
    due: dict[str, list[Any]], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    due["prewarms"] = [Prewarm(USER, CUE_AT)]
    due["reminders"] = [Due(subscription, DAY) for subscription in SUBSCRIPTIONS]

    counts, kicked = await run_tick(InMemoryBroker())

    assert sorted(kicked) == [
        (PREWARM_SESSION, (str(USER), CUE_AT.isoformat())),
        (SEND_REMINDER, (str(SUBSCRIPTIONS[0]), "2026-11-24")),
        (SEND_REMINDER, (str(SUBSCRIPTIONS[1]), "2026-11-24")),
    ]
    assert counts == {"prewarms": 1, "reminders": 2, "unreadable_zones": 0}
    # R7a: no push-off branch. The tick logs its counts.
    assert "cue tick" in caplog.text
    assert "'reminders': 2" in caplog.text


@pytest.mark.anyio
async def test_cue_tick_with_nothing_due_kicks_nothing(due: dict[str, list[Any]]) -> None:
    counts, kicked = await run_tick(InMemoryBroker())

    assert kicked == []
    assert counts == {"prewarms": 0, "reminders": 0, "unreadable_zones": 0}
