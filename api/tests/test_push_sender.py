import base64
import logging
import os
from typing import Any
from uuid import UUID

import pytest
import requests
from conftest import make_test_settings
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from py_vapid import Vapid
from requests.adapters import HTTPAdapter

from premove.push.keys import new_key_lines
from premove.push.sender import Subscription, WebPusher
from premove.settings import PLACEHOLDER, Settings

pytestmark = pytest.mark.anyio

ENDPOINT = "https://fcm.googleapis.com/fcm/send/secret-device-token"
PAYLOAD = {"title": "Premove", "body": "Today's session is ready", "url": "/session"}


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def public_point(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )


def push_settings() -> Settings:
    vapid = ec.generate_private_key(ec.SECP256R1())
    return make_test_settings().model_copy(
        update={
            "vapid_public_key": b64url(public_point(vapid)),
            "vapid_private_key": b64url(vapid.private_numbers().private_value.to_bytes(32)),
            "vapid_subject": "mailto:push@example.com",
        }
    )


def browser(endpoint: str = ENDPOINT) -> Subscription:
    """A subscription with real browser-side keys, made the way a browser makes them."""
    key = ec.generate_private_key(ec.SECP256R1())
    return Subscription(
        id=UUID("0190a000-0000-7000-8000-000000000001"),
        endpoint=endpoint,
        p256dh=b64url(public_point(key)),
        auth=b64url(os.urandom(16)),
    )


class FakePushService(HTTPAdapter):
    """Stands in for the push service. Answers every request with `status`."""

    def __init__(self, status: int = 201, error: Exception | None = None) -> None:
        super().__init__()
        self.status = status
        self.error = error
        self.requests: list[requests.PreparedRequest] = []

    def send(self, request: requests.PreparedRequest, *args: Any, **kwargs: Any) -> Any:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        response = requests.Response()
        response.status_code = self.status
        response.request = request
        response.url = request.url or ""
        response._content = b""
        if 300 <= self.status < 400:
            response.headers["Location"] = "https://internal.example/admin"
        return response


def pusher_with(service: FakePushService, settings: Settings | None = None) -> WebPusher:
    pusher = WebPusher(settings or push_settings())
    pusher.session.mount("https://", service)
    return pusher


async def test_201_is_sent_with_vapid_and_encryption_headers() -> None:
    service = FakePushService(201)

    assert await pusher_with(service).send(browser(), PAYLOAD) == "sent"
    [request] = service.requests
    assert request.url == ENDPOINT
    assert str(request.headers["Authorization"]).startswith("vapid t=")
    assert request.headers["Content-Encoding"] == "aes128gcm"
    assert request.headers["TTL"] == "3600"
    # The payload is encrypted, so the plain text never goes on the wire.
    assert isinstance(request.body, bytes)
    assert b"Premove" not in request.body


@pytest.mark.parametrize("status", [404, 410])
async def test_404_and_410_are_gone(status: int) -> None:
    assert await pusher_with(FakePushService(status)).send(browser(), PAYLOAD) == "gone"


async def test_500_is_failed() -> None:
    assert await pusher_with(FakePushService(500)).send(browser(), PAYLOAD) == "failed"


async def test_timeout_is_failed() -> None:
    service = FakePushService(error=requests.Timeout("slow"))

    assert await pusher_with(service).send(browser(), PAYLOAD) == "failed"


async def test_redirect_is_failed_and_not_followed() -> None:
    service = FakePushService(302)

    assert await pusher_with(service).send(browser(), PAYLOAD) == "failed"
    assert len(service.requests) == 1


def test_default_session_follows_no_redirects() -> None:
    assert WebPusher(push_settings()).session.max_redirects == 0


def test_a_passed_session_follows_no_redirects() -> None:
    assert WebPusher(push_settings(), requests.Session()).session.max_redirects == 0


async def test_endpoint_outside_push_hosts_is_failed_with_no_request() -> None:
    service = FakePushService(201)

    result = await pusher_with(service).send(browser("https://127.0.0.1/admin"), PAYLOAD)

    assert result == "failed"
    assert service.requests == []


async def test_push_off_is_failed_with_no_request() -> None:
    service = FakePushService(201)

    off = push_settings().model_copy(update={"vapid_private_key": PLACEHOLDER})

    assert await pusher_with(service, off).send(browser(), PAYLOAD) == "failed"
    assert service.requests == []


async def test_new_key_lines_make_a_pair_that_sends() -> None:
    public_line, private_line = new_key_lines()
    assert public_line.startswith("VAPID_PUBLIC_KEY=")
    assert private_line.startswith("VAPID_PRIVATE_KEY=")
    public, private = public_line.split("=", 1)[1], private_line.split("=", 1)[1]
    # The private key derives the public one, and the browser takes the public one as 65 bytes.
    derived = public_point(Vapid.from_string(private).private_key)
    assert b64url(derived) == public
    assert len(derived) == 65
    keys = {"vapid_public_key": public, "vapid_private_key": private}
    service = FakePushService(201)

    assert (
        await pusher_with(service, push_settings().model_copy(update=keys)).send(browser(), PAYLOAD)
        == "sent"
    )
    assert f"k={public}" in str(service.requests[0].headers["Authorization"])


async def test_logs_carry_the_id_and_result_but_never_the_endpoint_or_keys(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    subscription = browser()

    assert await pusher_with(FakePushService(500)).send(subscription, PAYLOAD) == "failed"

    assert str(subscription.id) in caplog.text
    assert "failed" in caplog.text
    for secret in (subscription.endpoint, "secret-device-token", subscription.auth):
        assert secret not in caplog.text
    assert subscription.p256dh not in caplog.text


async def test_a_corrupted_key_is_failed_and_logs_only_the_error_class(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    service = FakePushService(201)
    # 65 bytes in the uncompressed form, but off the P-256 curve. pywebpush does not wrap
    # the ValueError this raises in WebPushException.
    corrupted = Subscription(
        id=UUID("0190a000-0000-7000-8000-000000000002"),
        endpoint=ENDPOINT,
        p256dh=b64url(b"\x04" + b"\x01" * 64),
        auth=b64url(os.urandom(16)),
    )

    assert await pusher_with(service).send(corrupted, PAYLOAD) == "failed"

    assert service.requests == []
    [record] = [r for r in caplog.records if r.name == "premove.push.sender"]
    assert record.getMessage() == f"push failed: subscription {corrupted.id}, ValueError"
