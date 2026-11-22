import pytest
from taskiq import AsyncTaskiqTask, InMemoryBroker
from taskiq.kicker import AsyncKicker
from taskiq.schedule_sources import LabelScheduleSource

from premove.jobs.names import NIGHTLY_SYNC, PING
from premove_workers.tasks import NIGHTLY_SYNC_CRON, ping, register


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


def test_register_adds_both_tasks() -> None:
    broker = InMemoryBroker()

    register(broker)

    assert set(broker.get_all_tasks()) == {PING, NIGHTLY_SYNC}


@pytest.mark.anyio
async def test_nightly_sync_runs_daily_at_two_utc() -> None:
    broker = InMemoryBroker()
    register(broker)

    source = LabelScheduleSource(broker)
    # The scheduler calls startup first. It reads the labels.
    await source.startup()
    schedules = await source.get_schedules()

    assert [(s.task_name, s.cron) for s in schedules] == [(NIGHTLY_SYNC, NIGHTLY_SYNC_CRON)]
    assert NIGHTLY_SYNC_CRON == "0 2 * * *"
