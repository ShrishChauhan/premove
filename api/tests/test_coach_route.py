from typing import Any

import httpx
import pytest
from conftest import sign_in
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncConnection
from test_coach_gateway import GOOD, FakeLlm, FakeStore, coach_settings, llm_reply

from premove.coach.router import MAX_BODY_BYTES, get_coach_client
from premove.coach.store import get_coach_store
from premove.settings import get_settings

pytestmark = pytest.mark.anyio

URL = "/coach/explain"
START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def body(**update: Any) -> dict[str, Any]:
    return {
        "fen": START,
        "move_uci": "g1f3",
        "before": {"cp": 30, "pv": ["g1f3", "d7d5"]},
        "after": {"cp": 25, "pv": ["d7d5", "d2d4"]},
    } | update


@pytest.fixture
def llm(app: FastAPI) -> FakeLlm:
    fake = FakeLlm(lambda _: llm_reply(GOOD))
    client = httpx.AsyncClient(transport=httpx.MockTransport(fake))
    app.dependency_overrides[get_coach_client] = lambda: client
    return fake


@pytest.fixture
def store(app: FastAPI, llm: FakeLlm) -> FakeStore:
    fake = FakeStore()
    app.dependency_overrides[get_coach_store] = lambda: fake
    return fake


async def test_needs_sign_in(api: httpx.AsyncClient, store: FakeStore) -> None:
    assert (await api.post(URL, json=body())).status_code == 401


async def test_placeholder_key_gives_the_template(
    db: AsyncConnection, api: httpx.AsyncClient, store: FakeStore
) -> None:
    await sign_in(db, api)

    response = await api.post(URL, json=body())

    assert response.status_code == 200
    answer = response.json()
    assert (answer["source"], answer["reason"]) == ("template", "off")
    assert [s["fact_ids"] for s in answer["sentences"]] == [[f["id"]] for f in answer["facts"]]
    assert not store.charges


@pytest.mark.parametrize(
    "update",
    [
        {"move_uci": "e2e5"},
        {"fen": "8/8/8/8/8/8/8/8 w - - 0 1"},
        {"before": {"cp": 30, "pv": ["e7e5"]}},
    ],
)
async def test_illegal_input_is_422(
    db: AsyncConnection, api: httpx.AsyncClient, store: FakeStore, update: dict[str, Any]
) -> None:
    await sign_in(db, api)

    response = await api.post(URL, json=body(**update))

    assert response.status_code == 422


async def test_oversize_body_is_refused(
    db: AsyncConnection, api: httpx.AsyncClient, store: FakeStore
) -> None:
    await sign_in(db, api)

    response = await api.post(URL, json=body(pad="x" * MAX_BODY_BYTES))

    assert response.status_code == 413


async def test_store_trouble_gives_the_template_not_a_5xx(
    app: FastAPI, db: AsyncConnection, api: httpx.AsyncClient, llm: FakeLlm
) -> None:
    app.dependency_overrides[get_settings] = lambda: coach_settings()
    app.dependency_overrides[get_coach_store] = lambda: FakeStore(fail=frozenset({"usage"}))
    await sign_in(db, api)

    response = await api.post(URL, json=body())

    assert response.status_code == 200
    assert (response.json()["source"], response.json()["reason"]) == ("template", "budget")
    assert not llm.requests
