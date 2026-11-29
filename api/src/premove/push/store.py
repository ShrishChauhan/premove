"""Push subscription rules and storage."""

from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import PushSubscription, User

# Browsers registered to one user. A sixth new endpoint is refused.
MAX_SUBSCRIPTIONS = 5

# The browser push services. The worker POSTs to stored endpoints, so any other
# host is refused: a user must not aim the worker at an internal service.
# An entry that starts with "." matches any subdomain, never the bare name.
# Chrome uses FCM, Firefox uses Mozilla autopush, Edge uses WNS (host from the D6 review).
# Apple's web push docs say to allow https://*.push.apple.com.
PUSH_HOSTS = (
    "fcm.googleapis.com",
    "updates.push.services.mozilla.com",
    ".push.apple.com",
    ".notify.windows.com",
)


class TooManyDevices(Exception):
    """The user already has `MAX_SUBSCRIPTIONS` other endpoints."""


def is_push_endpoint(url: str) -> bool:
    """Return True for an https URL on a known push service, with no port or user info.

    An IP address or a look-alike such as `fcm.googleapis.com.evil.example` is False.
    """
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    host = parts.hostname
    if parts.scheme != "https" or host is None or port is not None or "@" in parts.netloc:
        return False
    return any(
        host.endswith(allowed) if allowed.startswith(".") else host == allowed
        for allowed in PUSH_HOSTS
    )


async def save_subscription(
    db: AsyncConnection, user_id: UUID, endpoint: str, p256dh: str, auth: str
) -> None:
    """Upsert one subscription on its endpoint.

    A known endpoint moves to `user_id` and takes the new keys. One browser
    belongs to the user who signed in on it last.

    Raises:
        TooManyDevices: when the endpoint is new to the user and they have the maximum.
    """
    # Lock the user row, so two requests at once cannot both pass the cap.
    await db.execute(select(User.id).where(User.id == user_id).with_for_update())
    others = await db.execute(
        select(func.count())
        .select_from(PushSubscription)
        .where(PushSubscription.user_id == user_id, PushSubscription.endpoint != endpoint)
    )
    if others.scalar_one() >= MAX_SUBSCRIPTIONS:
        raise TooManyDevices
    keys = {"user_id": user_id, "p256dh": p256dh, "auth": auth}
    await db.execute(
        insert(PushSubscription)
        .values(endpoint=endpoint, **keys)
        .on_conflict_do_update(index_elements=["endpoint"], set_=keys)
    )
