"""Push routes: the VAPID public key, the browser's subscription and the reminder state."""

from typing import Annotated, ClassVar, Literal, Self

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints, model_validator

from premove.auth.dependencies import CurrentUser
from premove.db.session import Db
from premove.profile.router import LimitedBodyRoute
from premove.push.choices import choose, reminder_state
from premove.push.store import TooManyDevices, is_push_endpoint, save_subscription
from premove.sessions.router import Now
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


class ReminderStatus(BaseModel):
    """Answer of `GET` and `PUT /push/reminder`."""

    # False after a turn-off. The cue job then sends nothing.
    on: bool
    # True when the end screen should offer to stop the reminder (design row D14).
    ask_to_stop: bool


class ReminderChoiceBody(BaseModel):
    """Body of `PUT /push/reminder`: one tap on the fade ask or the on and off control."""

    model_config = ConfigDict(extra="forbid")

    choice: Literal["off", "on", "keep"]
    # fade: the ask, which gives off or keep. control: the control, which gives off or on.
    source: Literal["fade", "control"]

    @model_validator(mode="after")
    def check_source(self) -> Self:
        """Refuse `on` from the ask and `keep` from the control."""
        allowed = {"fade": ("off", "keep"), "control": ("off", "on")}[self.source]
        if self.choice not in allowed:
            raise ValueError(f"{self.source} does not offer {self.choice}")
        return self


@router.get("/push/reminder")
async def get_reminder(user: CurrentUser, db: Db, now: Now) -> ReminderStatus:
    """Return whether the reminder is on and whether to offer to stop it."""
    state = await reminder_state(db, user.user_id, now)
    return ReminderStatus(on=state.on, ask_to_stop=state.ask_to_stop)


@router.put("/push/reminder")
async def put_reminder(
    body: ReminderChoiceBody, user: CurrentUser, db: Db, now: Now
) -> ReminderStatus:
    """Log one tap and return the new state. A tap that changes nothing logs nothing."""
    await choose(db, user.user_id, body.choice, body.source)
    state = await reminder_state(db, user.user_id, now)
    return ReminderStatus(on=state.on, ask_to_stop=state.ask_to_stop)
