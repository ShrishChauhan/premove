"""Task functions.

Plain functions. `register` adds them to a broker, so tests can use any broker.
"""

import logging
from dataclasses import asdict

from sqlalchemy.ext.asyncio import create_async_engine
from taskiq import AsyncBroker

from premove.db.engine import asyncpg_url
from premove.importer.lichess import export_client
from premove.importer.sync import sync_all
from premove.jobs.names import NIGHTLY_SYNC, PING
from premove.settings import get_settings

logger = logging.getLogger(__name__)

# Every account at 02:00 UTC. Per-timezone runs belong to later work.
NIGHTLY_SYNC_CRON = "0 2 * * *"


async def ping() -> str:
    """Log and return "pong", to check that the worker runs jobs."""
    logger.info("pong")
    return "pong"


async def nightly_sync() -> dict[str, int]:
    """Import new Lichess games for every linked account. Return the run's counts."""
    settings = get_settings()
    engine = create_async_engine(asyncpg_url(str(settings.database_url)))
    try:
        async with export_client(settings) as client:
            summary = await sync_all(engine.begin, client)
    finally:
        await engine.dispose()
    counts = {key: int(value) for key, value in asdict(summary).items()}
    logger.info("nightly sync done: %s", counts)
    return counts


def register(broker: AsyncBroker) -> None:
    """Register every task on the broker. The cron label lets `taskiq scheduler` send the sync."""
    broker.register_task(ping, task_name=PING)
    broker.register_task(
        nightly_sync, task_name=NIGHTLY_SYNC, schedule=[{"cron": NIGHTLY_SYNC_CRON}]
    )
