from collections.abc import Callable
from datetime import UTC, datetime

import httpx
import pytest

from premove.auth.lichess import USER_AGENT
from premove.importer.lichess import (
    RATE_LIMIT_PAUSE_S,
    LichessAccountMissing,
    LichessExportError,
    LichessRateLimited,
    export_lines,
)

pytestmark = pytest.mark.anyio

BODY = '{"id":"a"}\n\n{"id":"b"}\n'


class Sleeps:
    """A fake sleep that records how long each call waited."""

    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


def lichess(
    statuses: list[int], seen: list[httpx.Request] | None = None
) -> Callable[[], httpx.AsyncClient]:
    """A client whose answers follow the statuses in order. 200 sends BODY."""
    answers = iter(statuses)

    def handle(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        status = next(answers)
        return httpx.Response(status, text=BODY if status == 200 else "")

    return lambda: httpx.AsyncClient(
        base_url="https://lichess.test",
        transport=httpx.MockTransport(handle),
        headers={"User-Agent": USER_AGENT},
    )


async def collect(client: httpx.AsyncClient, **kwargs: object) -> list[str]:
    async with client:
        return [line async for line in export_lines(client, "Magnus", **kwargs)]  # type: ignore[arg-type]


async def test_request_asks_for_ndjson_with_since_and_max() -> None:
    seen: list[httpx.Request] = []
    since = datetime(2026, 11, 22, 3, 0, tzinfo=UTC)

    await collect(lichess([200], seen)(), since=since, max_games=100, sleep=Sleeps())

    request = seen[0]
    assert request.url.path == "/api/games/user/Magnus"
    assert request.headers["Accept"] == "application/x-ndjson"
    assert request.headers["User-Agent"] == USER_AGENT
    assert dict(request.url.params) == {
        "since": str(int(since.timestamp() * 1000)),
        "max": "100",
        "clocks": "true",
        "evals": "true",
        "opening": "true",
        "division": "true",
        "accuracy": "true",
        "finished": "true",
    }


async def test_request_leaves_out_since_and_max_when_not_given() -> None:
    seen: list[httpx.Request] = []

    await collect(lichess([200], seen)(), since=None, max_games=None, sleep=Sleeps())

    assert "since" not in seen[0].url.params
    assert "max" not in seen[0].url.params


async def test_yields_non_blank_lines_in_order() -> None:
    lines = await collect(lichess([200])(), since=None, max_games=None, sleep=Sleeps())

    assert lines == ['{"id":"a"}', '{"id":"b"}']


async def test_one_429_waits_a_full_minute_then_retries() -> None:
    sleeps = Sleeps()

    lines = await collect(lichess([429, 200])(), since=None, max_games=None, sleep=sleeps)

    assert sleeps.calls == [RATE_LIMIT_PAUSE_S]
    assert RATE_LIMIT_PAUSE_S == 60
    assert len(lines) == 2


async def test_two_429s_raise_rate_limited() -> None:
    with pytest.raises(LichessRateLimited):
        await collect(lichess([429, 429])(), since=None, max_games=None, sleep=Sleeps())


async def test_404_raises_account_missing() -> None:
    with pytest.raises(LichessAccountMissing):
        await collect(lichess([404])(), since=None, max_games=None, sleep=Sleeps())


async def test_other_status_raises_export_error() -> None:
    with pytest.raises(LichessExportError):
        await collect(lichess([500])(), since=None, max_games=None, sleep=Sleeps())


def test_specific_errors_are_export_errors() -> None:
    assert issubclass(LichessRateLimited, LichessExportError)
    assert issubclass(LichessAccountMissing, LichessExportError)
