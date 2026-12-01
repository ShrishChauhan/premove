"""Task functions.

Plain functions. `register` adds them to a broker, so tests can use any broker.
"""

import logging
from contextlib import AbstractAsyncContextManager
from dataclasses import asdict
from datetime import UTC, date, datetime
from typing import Annotated
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine
from taskiq import AsyncBroker, Context, TaskiqDepends, TaskiqEvents, TaskiqState
from taskiq.kicker import AsyncKicker

from premove.db.engine import asyncpg_url
from premove.importer.lichess import export_client
from premove.importer.sync import sync_all
from premove.jobs.names import CUE_TICK, NIGHTLY_SYNC, PING, PREWARM_SESSION, SEND_REMINDER
from premove.push import cues
from premove.push.cues import due_prewarms, due_reminders, tick_of, unreadable_zones
from premove.push.sender import SendResult, WebPusher
from premove.sessions.cache import ValkeyTodayCache, connect
from premove.settings import get_settings

logger = logging.getLogger(__name__)

# Every account at 02:00 UTC. Per-timezone runs belong to later work.
NIGHTLY_SYNC_CRON = "0 2 * * *"
# The cue tick. `premove.push.cues` sets the windows around each quarter hour.
CUE_TICK_CRON = "*/15 * * * *"


class WorkerResources:
    """The engine, today cache and pusher the cue tasks share. Each is built on first use."""

    def __init__(self) -> None:
        """Build nothing yet, so importing the worker needs no database or Valkey."""
        self._engine: AsyncEngine | None = None
        self._cache: ValkeyTodayCache | None = None
        self._pusher: WebPusher | None = None

    @property
    def push_enabled(self) -> bool:
        """True when the settings hold real VAPID keys."""
        return get_settings().push_enabled

    def connect(self) -> AbstractAsyncContextManager[AsyncConnection]:
        """A connection in its own transaction."""
        if self._engine is None:
            self._engine = create_async_engine(asyncpg_url(str(get_settings().database_url)))
        return self._engine.begin()

    @property
    def cache(self) -> ValkeyTodayCache:
        """The today cache on Valkey."""
        if self._cache is None:
            self._cache = connect(str(get_settings().valkey_url))
        return self._cache

    @property
    def pusher(self) -> WebPusher:
        """The web push sender."""
        if self._pusher is None:
            self._pusher = WebPusher(get_settings())
        return self._pusher

    async def close(self) -> None:
        """Close whatever was built."""
        if self._engine is not None:
            await self._engine.dispose()
        if self._cache is not None:
            await self._cache.close()
        if self._pusher is not None:
            self._pusher.session.close()
        self._engine, self._cache, self._pusher = None, None, None


resources = WorkerResources()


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


async def cue_tick(context: Annotated[Context, TaskiqDepends()]) -> dict[str, int]:
    """Find the due prewarms and reminders, and send one job for each. Return the counts.

    Each send runs as its own task, so one slow push service delays no one else.
    """
    tick = tick_of(datetime.now(UTC))
    async with resources.connect() as conn:
        prewarms = await due_prewarms(conn, tick)
        reminders = await due_reminders(conn, tick)
        unreadable = await unreadable_zones(conn)
    # Kick by name with string arguments, the same way the API kicks jobs.
    by_name: AsyncKicker[[str, str], None] = AsyncKicker(PREWARM_SESSION, context.broker, {})
    for job in prewarms:
        await by_name.kiq(str(job.user_id), job.cue_at.isoformat())
    by_name = AsyncKicker(SEND_REMINDER, context.broker, {})
    for due in reminders:
        await by_name.kiq(str(due.subscription_id), due.local_day.isoformat())
    counts = {
        "prewarms": len(prewarms),
        "reminders": len(reminders),
        "unreadable_zones": unreadable,
    }
    logger.info(
        "cue tick %s: %s, push_enabled %s", tick.isoformat(), counts, resources.push_enabled
    )
    return counts


async def prewarm_session(user_id: str, cue_at: str) -> None:
    """Build and cache one user's session before their cue."""
    await cues.prewarm(
        resources.connect, resources.cache, UUID(user_id), datetime.fromisoformat(cue_at)
    )


async def send_reminder(subscription_id: str, local_day: str) -> SendResult | None:
    """Claim and send one reminder. A redelivered job sends nothing."""
    return await cues.send_reminder(
        resources.connect, resources.pusher, UUID(subscription_id), date.fromisoformat(local_day)
    )


async def close_resources(_state: TaskiqState) -> None:
    """Close the shared engine, cache and pusher when the worker stops."""
    await resources.close()


def register(broker: AsyncBroker) -> None:
    """Register every task on the broker.

    Cron labels let `taskiq scheduler` send the sync and the cue tick.
    """
    broker.register_task(ping, task_name=PING)
    broker.register_task(
        nightly_sync, task_name=NIGHTLY_SYNC, schedule=[{"cron": NIGHTLY_SYNC_CRON}]
    )
    broker.register_task(cue_tick, task_name=CUE_TICK, schedule=[{"cron": CUE_TICK_CRON}])
    broker.register_task(prewarm_session, task_name=PREWARM_SESSION)
    broker.register_task(send_reminder, task_name=SEND_REMINDER)
    broker.add_event_handler(TaskiqEvents.WORKER_SHUTDOWN, close_resources)
