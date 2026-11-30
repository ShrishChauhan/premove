"""Send one web push message to one browser.

Logs carry the subscription id and the result, never the endpoint or the keys. A push
endpoint works as a secret: anyone who holds it with the keys can message that browser.
"""

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import UUID

import requests
from pywebpush import WebPushException, webpush

from premove.push.store import is_push_endpoint
from premove.settings import Settings

logger = logging.getLogger(__name__)

SendResult = Literal["sent", "gone", "failed"]

# Seconds the push service keeps an undelivered message. A reminder an hour late is stale.
TTL_S = 3600
# Seconds to wait for the push service. pywebpush is synchronous, so each send holds a thread.
TIMEOUT_S = 10


@dataclass(frozen=True)
class Subscription:
    """The fields of one `push_subscriptions` row that a send needs."""

    id: UUID
    endpoint: str
    p256dh: str
    auth: str


class Pusher(Protocol):
    """Sends one message. Tests replace `WebPusher` with a fake."""

    async def send(self, subscription: Subscription, payload: dict[str, str]) -> SendResult:
        """Send `payload` as JSON to `subscription`."""
        ...


class WebPusher:
    """Sends web push messages with pywebpush and the VAPID keys in `settings`.

    The session follows no redirects. A push service never redirects, so a 3xx could only
    aim the worker at another host.
    """

    def __init__(self, settings: Settings, session: requests.Session | None = None) -> None:
        """Use `session` for connection reuse, or a new one. Either way it follows no redirects."""
        self.settings = settings
        self.session = session or requests.Session()
        self.session.max_redirects = 0

    async def send(self, subscription: Subscription, payload: dict[str, str]) -> SendResult:
        """Encrypt and send `payload` to one browser.

        Returns:
            `sent` on 2xx. `gone` on 404 or 410: the browser dropped the subscription, so the
            caller deletes the row. `failed` on anything else, with no retry.
        """
        if not self.settings.push_enabled:
            return self._log(subscription, "failed", "push is off")
        # The store checks the host on save. Check again: a row may predate a host change.
        if not is_push_endpoint(subscription.endpoint):
            return self._log(subscription, "failed", "endpoint host refused")
        try:
            response = await asyncio.to_thread(self._post, subscription, payload)
        except WebPushException as error:
            status = error.response.status_code if error.response is not None else None
            if status in (404, 410):
                return self._log(subscription, "gone", f"status {status}")
            return self._log(subscription, "failed", f"status {status}")
        except requests.RequestException as error:
            # TooManyRedirects lands here for any 3xx. Log the class name only: the message
            # of a requests error can hold the URL.
            return self._log(subscription, "failed", type(error).__name__)
        except Exception as error:  # noqa: BLE001
            # A corrupted stored key raises a bare ValueError inside pywebpush. One bad row
            # must not crash the task. The class name only: a message may echo a key.
            return self._log(subscription, "failed", type(error).__name__)
        return self._log(subscription, "sent", f"status {response.status_code}")

    def _post(self, subscription: Subscription, payload: dict[str, str]) -> requests.Response:
        # pywebpush raises WebPushException for any status above 202.
        response = webpush(
            subscription_info={
                "endpoint": subscription.endpoint,
                "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
            },
            data=json.dumps(payload),
            vapid_private_key=self.settings.vapid_private_key,
            # A new dict per send: pywebpush writes the endpoint's origin into it as `aud`.
            vapid_claims={"sub": self.settings.vapid_subject},
            ttl=TTL_S,
            timeout=TIMEOUT_S,
            requests_session=self.session,
        )
        assert isinstance(response, requests.Response)  # Only curl=True returns a string.
        return response

    @staticmethod
    def _log(subscription: Subscription, result: SendResult, reason: str) -> SendResult:
        level = logging.INFO if result == "sent" else logging.WARNING
        logger.log(level, "push %s: subscription %s, %s", result, subscription.id, reason)
        return result
