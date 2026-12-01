import json
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.importer.lichess import RATE_LIMIT_PAUSE_S
from premove.importer.sync import (
    ACCOUNT_PAUSE_S,
    FIRST_SYNC_MAX_GAMES,
    NEXT_SYNC_MAX_GAMES,
    AccountToSync,
    sync_account,
    sync_all,
)

pytestmark = pytest.mark.anyio

NOW = datetime(2026, 11, 23, 2, 0, tzinfo=UTC)
LATER = NOW + timedelta(days=1)
# Stands for a dropped connection after two lines.
READ_ERROR = "read-error"

Answer = int | list[str] | str


async def insert_account(db: AsyncConnection, provider_user_id: str = "magnus") -> UUID:
    # A user with one linked Lichess account. Returns the linked account id.
    result = await db.execute(
        text(
            "WITH u AS (INSERT INTO users DEFAULT VALUES RETURNING id)"
            " INSERT INTO linked_accounts (user_id, provider, provider_user_id, username)"
            " SELECT id, 'lichess', :provider_user_id, :provider_user_id FROM u RETURNING id"
        ),
        {"provider_user_id": provider_user_id},
    )
    account_id: UUID = result.scalar_one()
    return account_id


def game(game_id: str, white: str = "magnus", black: str = "hikaru") -> str:
    return json.dumps(
        {
            "id": game_id,
            "variant": "standard",
            "speed": "blitz",
            "createdAt": 1_795_341_600_000,
            "moves": "e4 e5",
            "players": {
                "white": {"user": {"name": white, "id": white}},
                "black": {"user": {"name": black, "id": black}},
            },
            "winner": "white",
        }
    )


class BrokenStream(httpx.AsyncByteStream):
    """Sends some lines, then fails like a dropped connection."""

    def __init__(self, lines: list[str]) -> None:
        self._lines = lines

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for line in self._lines:
            yield (line + "\n").encode()
        raise httpx.ReadError("connection dropped")


class FakeLichess:
    """Answers each username's requests in order: a status, a list of lines or READ_ERROR."""

    def __init__(self, answers: dict[str, list[Answer]]) -> None:
        self.answers = {name: iter(items) for name, items in answers.items()}
        self.requests: list[httpx.Request] = []

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        answer = next(self.answers[request.url.path.rsplit("/", 1)[-1]])
        if answer == READ_ERROR:
            return httpx.Response(200, stream=BrokenStream([game("r1"), game("r2")]))
        if isinstance(answer, int):
            return httpx.Response(answer, text="")
        return httpx.Response(200, text="".join(line + "\n" for line in answer))

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url="https://lichess.test", transport=httpx.MockTransport(self.handle)
        )


class Sleeps:
    """A fake sleep that records how long each call waited."""

    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


def savepoints(db: AsyncConnection) -> Callable[[], AbstractAsyncContextManager[AsyncConnection]]:
    # Stands in for engine.begin: each account runs in a savepoint of the test transaction.
    @asynccontextmanager
    async def connect() -> AsyncIterator[AsyncConnection]:
        async with db.begin_nested():
            yield db

    return connect


async def account(db: AsyncConnection, account_id: UUID) -> AccountToSync:
    result = await db.execute(
        text(
            "SELECT id, username, provider_user_id, last_synced_at"
            " FROM linked_accounts WHERE id = :id"
        ),
        {"id": account_id},
    )
    return AccountToSync(*result.one())


async def count(db: AsyncConnection, table: str) -> int:
    result = await db.execute(text(f"SELECT count(*) FROM {table}"))
    value: int = result.scalar_one()
    return value


async def games_of(db: AsyncConnection, account_id: UUID) -> int:
    result = await db.execute(
        text("SELECT count(*) FROM games WHERE linked_account_id = :id"), {"id": account_id}
    )
    value: int = result.scalar_one()
    return value


async def run_account(
    db: AsyncConnection, lichess: FakeLichess, account_id: UUID, now: datetime, **kwargs: int
) -> tuple[int, int]:
    async with lichess.client() as client:
        done = await sync_account(
            db, client, await account(db, account_id), now=now, sleep=Sleeps(), **kwargs
        )
    return done.new_games, done.skipped


async def test_first_sync_takes_the_last_100_games(db: AsyncConnection) -> None:
    account_id = await insert_account(db)
    lichess = FakeLichess({"magnus": [[game("g1"), game("g2")]]})

    assert await run_account(db, lichess, account_id, NOW) == (2, 0)

    params = dict(lichess.requests[0].url.params)
    assert params["max"] == str(FIRST_SYNC_MAX_GAMES)
    assert "since" not in params
    assert await count(db, "games") == 2
    assert await count(db, "game_exports") == 2
    assert (await account(db, account_id)).last_synced_at == NOW


async def test_second_run_imports_nothing_new(db: AsyncConnection) -> None:
    account_id = await insert_account(db)
    lines = [game("g1"), game("g2")]
    lichess = FakeLichess({"magnus": [lines, lines]})
    await run_account(db, lichess, account_id, NOW)

    assert await run_account(db, lichess, account_id, LATER) == (0, 0)

    params = dict(lichess.requests[1].url.params)
    assert params["since"] == str(int((NOW - timedelta(hours=24)).timestamp() * 1000))
    assert params["max"] == str(NEXT_SYNC_MAX_GAMES)
    assert await count(db, "games") == 2
    assert await count(db, "game_exports") == 2
    assert (await account(db, account_id)).last_synced_at == LATER


async def test_sync_stores_the_owner_rating(db: AsyncConnection) -> None:
    account_id = await insert_account(db)
    rated = json.loads(game("g1", white="hikaru", black="magnus"))
    rated["players"]["white"]["rating"] = 2800
    rated["players"]["black"]["rating"] = 2850
    lichess = FakeLichess({"magnus": [[json.dumps(rated), game("g2")]]})

    await run_account(db, lichess, account_id, NOW)

    result = await db.execute(text("SELECT provider_game_id, rating FROM games ORDER BY 1"))
    assert [tuple(row) for row in result] == [("g1", 2850), ("g2", None)]


async def test_chunks_store_every_game(db: AsyncConnection) -> None:
    account_id = await insert_account(db)
    lichess = FakeLichess({"magnus": [[game(f"g{i}") for i in range(5)]]})

    assert await run_account(db, lichess, account_id, NOW, chunk_size=2) == (5, 0)
    assert await count(db, "games") == 5


async def test_a_skipped_line_stores_nothing(db: AsyncConnection) -> None:
    account_id = await insert_account(db)
    other = game("x1", white="carlsen")
    lichess = FakeLichess({"magnus": [[game("g1"), "{not json", other]]})

    assert await run_account(db, lichess, account_id, NOW) == (1, 2)
    assert await count(db, "game_exports") == 1


async def test_a_shared_game_is_stored_per_account(db: AsyncConnection) -> None:
    magnus = await insert_account(db, "magnus")
    hikaru = await insert_account(db, "hikaru")
    shared = game("g1")
    lichess = FakeLichess({"magnus": [[shared]], "hikaru": [[shared]]})

    await run_account(db, lichess, magnus, NOW)
    await run_account(db, lichess, hikaru, NOW)

    # Decision 1: each account keeps its own copy, so a forged line fools only its sender.
    assert await count(db, "game_exports") == 2
    assert await count(db, "games") == 2


async def test_sync_all_skips_a_missing_account(db: AsyncConnection) -> None:
    gone = await insert_account(db, "gone")
    magnus = await insert_account(db, "magnus")
    lichess = FakeLichess({"gone": [404], "magnus": [[game("g1")]]})

    async with lichess.client() as client:
        summary = await sync_all(savepoints(db), client, now_fn=lambda: NOW, sleep=Sleeps())

    assert (summary.accounts, summary.failed, summary.new_games) == (2, 1, 1)
    assert (await account(db, gone)).last_synced_at is None
    assert (await account(db, magnus)).last_synced_at == NOW


async def test_sync_all_pauses_between_accounts(db: AsyncConnection) -> None:
    await insert_account(db, "magnus")
    await insert_account(db, "hikaru")
    lichess = FakeLichess({"magnus": [[game("g1")]], "hikaru": [[game("g1")]]})
    sleeps = Sleeps()

    async with lichess.client() as client:
        await sync_all(savepoints(db), client, now_fn=lambda: NOW, sleep=sleeps)

    assert sleeps.calls == [ACCOUNT_PAUSE_S]


async def test_sync_all_stops_on_rate_limit(db: AsyncConnection) -> None:
    await insert_account(db, "magnus")
    await insert_account(db, "hikaru")
    await insert_account(db, "alireza")
    lichess = FakeLichess({"magnus": [[game("g1")]], "hikaru": [429, 429], "alireza": []})
    sleeps = Sleeps()

    async with lichess.client() as client:
        summary = await sync_all(savepoints(db), client, now_fn=lambda: NOW, sleep=sleeps)

    assert summary.rate_limited
    assert [r.url.path for r in lichess.requests] == ["/api/games/user/magnus"] + [
        "/api/games/user/hikaru"
    ] * 2
    # One pause before hikaru, one 429 wait, no pause after the stop.
    assert sleeps.calls == [ACCOUNT_PAUSE_S, RATE_LIMIT_PAUSE_S]


@pytest.mark.parametrize("answer", [500, READ_ERROR], ids=["status-500", "read-error"])
async def test_a_failed_export_leaves_no_rows(db: AsyncConnection, answer: Answer) -> None:
    account_id = await insert_account(db)
    lichess = FakeLichess({"magnus": [answer]})

    async with lichess.client() as client:
        summary = await sync_all(
            savepoints(db), client, chunk_size=1, now_fn=lambda: NOW, sleep=Sleeps()
        )

    assert summary.failed == 1
    assert await count(db, "games") == 0
    assert await count(db, "game_exports") == 0
    assert (await account(db, account_id)).last_synced_at is None
