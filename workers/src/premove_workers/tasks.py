"""Task functions.

Plain functions. `worker.py` registers them on the broker, so tests can use any broker.
"""

import logging

logger = logging.getLogger(__name__)


async def ping() -> str:
    """Log and return "pong", to check that the worker runs jobs."""
    logger.info("pong")
    return "pong"
