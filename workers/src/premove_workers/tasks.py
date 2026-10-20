import logging

logger = logging.getLogger(__name__)


# Plain functions. worker.py registers them on the broker, so tests can use any broker.
async def ping() -> str:
    logger.info("pong")
    return "pong"
