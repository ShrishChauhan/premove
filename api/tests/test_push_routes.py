from typing import Any
from uuid import UUID

import httpx
import pytest
from conftest import make_test_settings, sign_in
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.push.store import MAX_SUBSCRIPTIONS
from premove.settings import Settings, get_settings

pytestmark = pytest.mark.anyio

KEY_URL = "/push/key"
URL = "/push/subscription"
ENDPOINT = "https://fcm.googleapis.com/fcm/send/abc"
PUBLIC_KEY = "BPublicKeyForTests_-"


def subscription(endpoint: str = ENDPOINT, **keys: Any) -> dict[str, Any]:
    return {"endpoint": endpoint, "keys": {"p256dh": "BKeyOne_-", "auth": "authOne"} | keys}


def with_push_keys() -> Settings:
    return make_test_settings().model_copy(
        update={"vapid_public_key": PUBLIC_KEY, "vapid_private_key": "private-for-tests"}
    )


async def saved(db: AsyncConnection) -> list[tuple[UUID, str, str, str]]:
    result = await db.execute(
        text("SELECT user_id, endpoint, p256dh, auth FROM push_subscriptions ORDER BY endpoint")
    )
    return [(row[0], row[1], row[2], row[3]) for row in result.all()]


async def test_key_needs_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.get(KEY_URL)).status_code == 401


async def test_key_is_404_while_keys_are_placeholders(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)

    response = await api.get(KEY_URL)

    assert response.status_code == 404
    assert response.json() == {"detail": "Push is off"}


async def test_key_returns_the_public_key(
    app: FastAPI, db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    app.dependency_overrides[get_settings] = with_push_keys
    await sign_in(db, api)

    response = await api.get(KEY_URL)

    assert response.status_code == 200
    assert response.json() == {"public_key": PUBLIC_KEY}


async def test_put_needs_sign_in(api: httpx.AsyncClient) -> None:
    assert (await api.put(URL, json=subscription())).status_code == 401


async def test_put_saves_one_row(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    user_id = await sign_in(db, api)

    response = await api.put(URL, json=subscription())

    assert response.status_code == 204
    assert await saved(db) == [(user_id, ENDPOINT, "BKeyOne_-", "authOne")]


async def test_repeat_put_updates_keys_and_keeps_one_row(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    user_id = await sign_in(db, api)
    await api.put(URL, json=subscription())

    response = await api.put(URL, json=subscription(p256dh="BKeyTwo", auth="authTwo"))

    assert response.status_code == 204
    assert await saved(db) == [(user_id, ENDPOINT, "BKeyTwo", "authTwo")]


async def test_same_endpoint_from_another_user_moves_to_that_user(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api, "Magnus")
    await api.put(URL, json=subscription())
    hikaru = await sign_in(db, api, "Hikaru")

    response = await api.put(URL, json=subscription())

    assert response.status_code == 204
    assert [row[0] for row in await saved(db)] == [hikaru]


async def test_sixth_device_is_409(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api)
    for n in range(MAX_SUBSCRIPTIONS):
        assert (await api.put(URL, json=subscription(f"{ENDPOINT}{n}"))).status_code == 204

    response = await api.put(URL, json=subscription(f"{ENDPOINT}new"))

    assert response.status_code == 409
    assert response.json() == {"detail": "Too many devices"}
    assert len(await saved(db)) == MAX_SUBSCRIPTIONS


async def test_known_endpoint_still_upserts_at_the_cap(
    db: AsyncConnection, api: httpx.AsyncClient
) -> None:
    await sign_in(db, api)
    for n in range(MAX_SUBSCRIPTIONS):
        await api.put(URL, json=subscription(f"{ENDPOINT}{n}"))

    response = await api.put(URL, json=subscription(f"{ENDPOINT}0", auth="authTwo"))

    assert response.status_code == 204
    assert ("authTwo" in {row[3] for row in await saved(db)}) is True


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://fcm.googleapis.com/fcm/send/abc",
        "https://FCM.googleapis.com/wp/abc",
        "https://updates.push.services.mozilla.com/wpush/v2/abc",
        "https://web.push.apple.com/abc",
        "https://wns2-par02p.notify.windows.com/w/?token=abc",
    ],
)
async def test_known_push_hosts_are_accepted(
    db: AsyncConnection, api: httpx.AsyncClient, endpoint: str
) -> None:
    await sign_in(db, api)

    assert (await api.put(URL, json=subscription(endpoint))).status_code == 204


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/abc",
        "https://127.0.0.1/hook",
        "https://10.0.0.5:8000/hook",
        "https://[::1]/hook",
        "https://localhost/hook",
        "https://api.internal/hook",
        "https://fcm.googleapis.com.evil.example/abc",
        "https://evilfcm.googleapis.com/abc",
        "https://notify.windows.com.evil.example/abc",
        "https://evilnotify.windows.com/abc",
        "https://fcm.googleapis.com@evil.example/abc",
        "https://fcm.googleapis.com:8443/abc",
        "https://fcm.googleapis.com/" + "a" * 1024,
    ],
)
async def test_other_endpoints_are_422(
    db: AsyncConnection, api: httpx.AsyncClient, endpoint: str
) -> None:
    await sign_in(db, api)

    response = await api.put(URL, json=subscription(endpoint))

    assert response.status_code == 422
    assert await saved(db) == []


@pytest.mark.parametrize(
    "body",
    [
        subscription() | {"expirationTime": None},
        subscription(p256dh="a" * 129),
        subscription(auth="not base64!"),
        {"endpoint": ENDPOINT, "keys": {"p256dh": "BKeyOne"}},
    ],
)
async def test_bad_body_is_422(
    db: AsyncConnection, api: httpx.AsyncClient, body: dict[str, Any]
) -> None:
    await sign_in(db, api)

    assert (await api.put(URL, json=body)).status_code == 422


async def test_body_over_4kb_is_413(db: AsyncConnection, api: httpx.AsyncClient) -> None:
    await sign_in(db, api)

    response = await api.put(URL, json=subscription(p256dh="a" * 5000))

    assert response.status_code == 413
