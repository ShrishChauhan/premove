"""Push routes: the VAPID public key and the browser's subscription."""

from typing import Annotated, ClassVar

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints

from premove.auth.dependencies import CurrentUser
from premove.db.session import Db
from premove.profile.router import LimitedBodyRoute
from premove.push.store import TooManyDevices, is_push_endpoint, save_subscription
from premove.settings import Settings, get_settings


class PushBodyRoute(LimitedBodyRoute):
    """A subscription is under 1.5 KB. Refuse bodies over 4 KB."""

    max_body_bytes: ClassVar[int] = 4 * 1024


router = APIRouter(route_class=PushBodyRoute)


def check_endpoint(url: str) -> str:
    """Accept only an https URL on a known push service.

    Raises:
        ValueError: for any other URL.
    """
    if not is_push_endpoint(url):
        raise ValueError("endpoint is not a known push service")
    return url


Endpoint = Annotated[str, StringConstraints(max_length=1024), AfterValidator(check_endpoint)]
# base64url, as `PushSubscription.toJSON()` gives it. Some browsers keep the padding.
Base64Url = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]+={0,2}$", max_length=128)]


class PushKey(BaseModel):
    """Answer of `GET /push/key`."""

    # The VAPID public key, base64url. The browser passes it to `pushManager.subscribe`.
    public_key: str


class PushKeys(BaseModel):
    """The browser's encryption keys for one subscription."""

    model_config = ConfigDict(extra="forbid")

    p256dh: Base64Url
    auth: Base64Url


class PushSubscriptionBody(BaseModel):
    """Body of `PUT /push/subscription`: `endpoint` and `keys` of the browser subscription."""

    model_config = ConfigDict(extra="forbid")

    endpoint: Endpoint
    keys: PushKeys


@router.get("/push/key", responses={404: {"description": "Push is off"}})
async def get_push_key(
    user: CurrentUser, settings: Annotated[Settings, Depends(get_settings)]
) -> PushKey:
    """Return the VAPID public key the browser subscribes with.

    Raises:
        HTTPException: 404 while the server has no real VAPID keys. The web app then
            hides the reminder prompt.
    """
    if not settings.push_enabled:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Push is off")
    return PushKey(public_key=settings.vapid_public_key)


@router.put(
    "/push/subscription",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={409: {"description": "Too many devices"}},
)
async def put_push_subscription(body: PushSubscriptionBody, user: CurrentUser, db: Db) -> None:
    """Save this browser's push subscription for the signed-in user.

    A known endpoint moves to this user and takes the new keys, so a repeat is safe.

    Raises:
        HTTPException: 409 when the user has 5 other browsers subscribed.
    """
    try:
        await save_subscription(db, user.user_id, body.endpoint, body.keys.p256dh, body.keys.auth)
    except TooManyDevices:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Too many devices"
        ) from None
