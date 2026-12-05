from collections.abc import AsyncIterator
from typing import Any
from uuid import uuid4

import httpx
import pytest
from conftest import sign_in
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection
from test_linked_accounts import link, sign_in_google

pytestmark = pytest.mark.anyio

URL = "/guest-upload"
EPD = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq -"


def attempt(**overrides: Any) -> dict[str, Any]:
    return {
        "kind": "better_move",
        "role": "warm_up",
        "game_id": "AbCd1234",
        "ply": 2,
        "epd": EPD,
        "solution_uci": ["d7d5"],
        "correct": True,
        "hints_used": 0,
        "time_ms": 4200,
        "skipped": False,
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
    assert response.json()["detail"] == "The report is for another player"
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
        upload(attempts=[attempt(role="stretch")]),
        upload(attempts=[attempt(game_id="abc")]),
        upload(attempts=[attempt(ply=0)]),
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
        "stretch-role",
        "short-game-id",
        "ply-0",
    ],
)
async def test_invalid_upload_is_rejected(
    db: AsyncConnection, api: httpx.AsyncClient, body: dict[str, Any]
) -> None:
    await sign_in(db, api, "Magnus")

    response = await api.post(URL, json=body)

    assert response.status_code == 422
    assert await rows(db) == 0


async def test_stored_attempts_keep_kind_role_and_origin(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api, "Magnus")
    sent = [
        attempt(),
        attempt(kind="which_blunder", role="core", game_id="ZyXw9876", ply=31),
        attempt(role="close", correct=False, hints_used=1),
    ]

    response = await api.post(URL, json=upload(attempts=sent))

    assert response.status_code == 201
    stored = (await db.execute(text("SELECT attempts FROM guest_uploads"))).scalar_one()
    kept = [(a["kind"], a["role"], a["game_id"], a["ply"]) for a in stored]
    assert kept == [
        ("better_move", "warm_up", "AbCd1234", 2),
        ("which_blunder", "core", "ZyXw9876", 31),
        ("better_move", "close", "AbCd1234", 2),
    ]


async def test_skipped_attempt_cannot_be_correct(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api, "Magnus")

    response = await api.post(URL, json=upload(attempts=[attempt(skipped=True)]))

    assert response.status_code == 422
    assert await rows(db) == 0


async def test_hinted_attempt_cannot_be_correct(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api, "Magnus")

    response = await api.post(URL, json=upload(attempts=[attempt(hints_used=1)]))

    assert response.status_code == 422
    assert await rows(db) == 0


async def test_attempt_over_one_hour_is_rejected(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api, "Magnus")

    response = await api.post(URL, json=upload(attempts=[attempt(time_ms=3_600_001)]))

    assert response.status_code == 422
    assert await rows(db) == 0


@pytest.mark.parametrize("field", ["game_id", "ply"])
async def test_attempt_without_origin_is_rejected(
    db: AsyncConnection, api: httpx.AsyncClient, field: str
) -> None:
    await sign_in(db, api, "Magnus")
    sent = attempt()
    del sent[field]

    response = await api.post(URL, json=upload(attempts=[sent]))

    assert response.status_code == 422
    assert await rows(db) == 0


async def test_puzzle_kind_is_rejected(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api, "Magnus")

    response = await api.post(URL, json=upload(attempts=[attempt(kind="puzzle")]))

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


# Chess.com guest reports (CC3).
UUID_ID = "0f1e2d3c-4b5a-6978-8a9b-0c1d2e3f4a5b"


def chesscom_upload(username: str = "ccguest", **overrides: Any) -> dict[str, Any]:
    report = {"provider": "chesscom", "username": username, "sample": {"games": 3}}
    return upload(report=report, attempts=[attempt(game_id=UUID_ID)]) | overrides


async def test_chesscom_report_with_the_same_link_is_stored(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in_google(db, api)
    await link(api, "CCGuest")

    response = await api.post(URL, json=chesscom_upload("ccguest"))

    assert response.status_code == 201
    assert await rows(db) == 1


async def test_chesscom_report_without_a_chesscom_link_waits(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in_google(db, api)

    response = await api.post(URL, json=chesscom_upload())

    assert response.status_code == 409
    assert response.json()["detail"] == "No linked account for this site"
    assert await rows(db) == 0


async def test_chesscom_report_of_another_name_is_rejected(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in_google(db, api)
    await link(api, "someone_else")

    response = await api.post(URL, json=chesscom_upload())

    assert response.status_code == 422
    assert response.json()["detail"] == "The report is for another player"
    assert await rows(db) == 0


async def test_lichess_report_of_a_chesscom_only_user_waits(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in_google(db, api)
    await link(api, "magnus")

    response = await api.post(URL, json=upload())

    assert response.status_code == 409
    assert await rows(db) == 0


async def test_lichess_report_with_provider_is_stored(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api, "Magnus")

    response = await api.post(
        URL, json=upload(report={"provider": "lichess", "username": "magnus"})
    )

    assert response.status_code == 201


@pytest.mark.parametrize(
    "body",
    [
        chesscom_upload(attempts=[attempt(game_id="AbCd1234")]),
        upload(attempts=[attempt(game_id=UUID_ID)]),
        chesscom_upload(attempts=[attempt(game_id=UUID_ID.upper())]),
        upload(report={"provider": "fics", "username": "magnus"}),
    ],
    ids=["lichess-id-in-chesscom-report", "uuid-in-lichess-report", "upper-uuid", "bad-site"],
)
async def test_game_id_must_fit_the_report_site(
    db: AsyncConnection, api: httpx.AsyncClient, body: dict[str, Any]
) -> None:
    await sign_in_google(db, api)
    await link(api, "ccguest")

    response = await api.post(URL, json=body)

    assert response.status_code == 422
    assert await rows(db) == 0
