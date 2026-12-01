"""Lichess games export for a server-side import (`sync_account`).

Lichess asks for one request at a time. On 429 the client waits a full minute and tries once more.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import datetime

import httpx

from premove.auth.lichess import USER_AGENT
from premove.settings import Settings

TIMEOUT_S = 30.0
RATE_LIMIT_PAUSE_S = 60
# The D1 sign-in client sends this agent and Lichess accepts it. Lichess answers 404 to some
# default agents, which would look like a missing account here.
EXPORT_USER_AGENT = USER_AGENT
# The same flags as the browser import in web/lib/lichess/games.ts, so both parse one shape.
EXPORT_FLAGS = {
    "clocks": "true",
    "evals": "true",
    "opening": "true",
    "division": "true",
    "accuracy": "true",
    "finished": "true",
}

Sleep = Callable[[float], Awaitable[None]]


class LichessExportError(Exception):
    """The games export failed with an error status."""


class LichessRateLimited(LichessExportError):
    """Lichess answered 429 twice, a full minute apart."""


class LichessAccountMissing(LichessExportError):
    """Lichess has no account with this username (404)."""


def export_client(settings: Settings) -> httpx.AsyncClient:
    """Build the HTTP client for exports. The caller closes it."""
    return httpx.AsyncClient(
        base_url=settings.lichess_url,
        timeout=TIMEOUT_S,
        headers={"User-Agent": EXPORT_USER_AGENT},
    )


async def export_lines(
    client: httpx.AsyncClient,
    username: str,
    *,
    since: datetime | None,
    max_games: int | None,
    sleep: Sleep = asyncio.sleep,
) -> AsyncIterator[str]:
    """Stream a user's finished games as raw export lines, newest first.

    Args:
        client: A client from `export_client`, or a mocked one in tests.
        username: The Lichess username.
        since: Only games created at or after this time. None means no lower bound.
        max_games: The most games to return. None means no limit.
        sleep: Waits before the retry after a 429. Tests pass a fake.

    Yields:
        One JSON game per line, as text. Blank lines are dropped.

    Raises:
        LichessRateLimited: Two 429 answers.
        LichessAccountMissing: The account does not exist.
        LichessExportError: Any other error status.
    """
    params = dict(EXPORT_FLAGS)
    if since is not None:
        params["since"] = str(int(since.timestamp() * 1000))
    if max_games is not None:
        params["max"] = str(max_games)
    path = f"/api/games/user/{username}"
    headers = {"Accept": "application/x-ndjson"}

    for attempt in range(2):
        async with client.stream("GET", path, params=params, headers=headers) as response:
            if response.status_code == 429:
                if attempt == 0:
                    await sleep(RATE_LIMIT_PAUSE_S)
                    continue
                raise LichessRateLimited(username)
            if response.status_code == 404:
                raise LichessAccountMissing(username)
            if response.status_code != 200:
                raise LichessExportError(f"{username}: status {response.status_code}")
            async for line in response.aiter_lines():
                if line.strip():
                    yield line
            return
