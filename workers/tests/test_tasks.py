import pytest
from taskiq import AsyncTaskiqTask, InMemoryBroker
from taskiq.kicker import AsyncKicker

from premove.jobs.names import PING
from premove_workers.tasks import ping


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
