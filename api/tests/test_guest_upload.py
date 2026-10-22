from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

import httpx
import pytest
from conftest import sign_in
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

pytestmark = pytest.mark.anyio

URL = "/guest-upload"
EPD = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq -"


def attempt(**overrides: Any) -> dict[str, Any]:
    return {
        "epd": EPD,
        "solution_uci": ["d7d5"],
        "correct": True,
        "hints_used": 0,
        "time_ms": 4200,
    } | overrides


def upload(**overrides: Any) -> dict[str, Any]:
    return {
        "client_id": str(uuid4()),
        "report": {"username": "magnus", "sample": {"games": 50}},
        "attempts": [attempt()],
    } | overrides


async def rows(db: AsyncConnection) -> int:
    return int((await db.execute(text("SELECT count(*) FROM guest_uploads"))).scalar_one())


async def test_first_upload_is_stored(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api, "Magnus")
    body = upload()

    response = await api.post(URL, json=body)

    assert response.status_code == 201
    assert response.json() == {"client_id": body["client_id"], "stored": True}
    stored = (await db.execute(text("SELECT user_id, report, attempts FROM guest_uploads"))).one()
    assert tuple(stored) == (user_id, body["report"], body["attempts"])


async def test_repeat_upload_stores_nothing(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api, "Magnus")
    body = upload()
    await api.post(URL, json=body)

    response = await api.post(URL, json=body | {"attempts": []})

    assert response.status_code == 200
    assert response.json()["stored"] is False
    assert await rows(db) == 1


async def test_upload_without_attempts_is_stored(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api, "Magnus")

    response = await api.post(URL, json=upload(attempts=[]))

    assert response.status_code == 201


async def test_report_of_another_player_is_rejected(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api, "Magnus")

    response = await api.post(URL, json=upload(report={"username": "hikaru"}))

    assert response.status_code == 422
    assert await rows(db) == 0


@pytest.mark.parametrize(
    "body",
    [
        upload(report={"username": "magnus", "padding": "x" * 70_000}),
        upload(attempts=[attempt()] * 31),
        upload(attempts=[attempt(hints_used=4)]),
        upload(attempts=[attempt(time_ms=-1)]),
        upload(attempts=[attempt(solution_uci=[])]),
        upload(attempts=[attempt(solution_uci=["e2e9"])]),
        upload(report={"sample": {}}),
        upload(client_id="not-a-uuid"),
    ],
    ids=[
        "report-over-64kb",
        "31-attempts",
        "hints-4",
        "negative-time",
        "no-solution",
        "bad-uci",
        "report-without-username",
        "bad-client-id",
    ],
)
async def test_invalid_upload_is_rejected(
    db: AsyncConnection, api: httpx.AsyncClient, body: dict[str, Any]
) -> None:
    await sign_in(db, api, "Magnus")

    response = await api.post(URL, json=body)

    assert response.status_code == 422
    assert await rows(db) == 0


async def test_upload_needs_sign_in(api: httpx.AsyncClient) -> None:
    response = await api.post(URL, json=upload())

    assert response.status_code == 401


async def test_body_over_256kb_is_refused_before_parsing(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api, "Magnus")
    body = upload(report={"username": "magnus", "padding": "x" * 300_000})

    response = await api.post(URL, json=body)

    assert response.status_code == 413


async def test_body_without_content_length_is_refused(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api, "Magnus")

    async def chunks() -> AsyncIterator[bytes]:
        yield b'{"client_id": '
        yield b"null}"

    response = await api.post(URL, content=chunks(), headers={"Content-Type": "application/json"})

    assert response.status_code == 411
