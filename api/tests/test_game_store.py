from typing import Any, cast
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.importer.store import PostgresGameStore, game_key

pytestmark = pytest.mark.anyio


def test_game_key_names_provider_account_and_game() -> None:
    account_id = UUID("12345678-1234-5678-1234-567812345678")

    assert game_key("lichess", "abcd1234", account_id) == f"lichess/{account_id}/abcd1234"


async def test_put_many_stores_new_keys_and_counts_them(db: AsyncConnection) -> None:
    store = PostgresGameStore(db)

    stored = await store.put_many({"lichess/a": '{"id":"a"}', "lichess/b": '{"id":"b"}'})

    assert stored == 2
    assert await store.get("lichess/a") == '{"id":"a"}'
    assert await store.get("lichess/b") == '{"id":"b"}'


async def test_repeat_put_many_stores_nothing_and_keeps_first_body(db: AsyncConnection) -> None:
    store = PostgresGameStore(db)
    await store.put_many({"lichess/a": "first"})

    stored = await store.put_many({"lichess/a": "second"})

    assert stored == 0
    assert await store.get("lichess/a") == "first"


async def test_get_unknown_key_returns_none(db: AsyncConnection) -> None:
    assert await PostgresGameStore(db).get("lichess/missing") is None


async def test_put_many_with_no_items_makes_no_query() -> None:
    class NoQuery:
        async def execute(self, *args: Any, **kwargs: Any) -> None:
            raise AssertionError("no query expected")

    store = PostgresGameStore(cast(AsyncConnection, NoQuery()))

    assert await store.put_many({}) == 0


async def test_get_many_returns_known_keys_only(db: AsyncConnection) -> None:
    store = PostgresGameStore(db)
    await store.put_many({"lichess/a": "body a", "lichess/b": "body b"})

    found = await store.get_many(["lichess/a", "lichess/b", "lichess/missing"])

    assert found == {"lichess/a": "body a", "lichess/b": "body b"}


async def test_get_many_with_no_keys_makes_no_query() -> None:
    class NoQuery:
        async def execute(self, *args: Any, **kwargs: Any) -> None:
            raise AssertionError("no query expected")

    store = PostgresGameStore(cast(AsyncConnection, NoQuery()))

    assert await store.get_many([]) == {}
