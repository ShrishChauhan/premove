"""Training settings: the setup choices of the signed-in user."""

from datetime import time
from functools import cache
from importlib.resources import files
from typing import Annotated, Literal, cast

from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert

from premove.auth.dependencies import CurrentUser
from premove.db.models import TrainingSettings, User
from premove.db.session import Db
from premove.profile.router import LimitedBodyRoute
from premove.sessions.cache import TodayCacheDep

router = APIRouter(route_class=LimitedBodyRoute)


@cache
def known_timezones() -> frozenset[str]:
    """Return the IANA timezone names from the `tzdata` package.

    `zoneinfo.available_timezones()` also lists system files such as "localtime" on
    Linux, so it differs by platform. "Factory" is a placeholder zone with no offset.
    """
    names = files("tzdata").joinpath("zones").read_text(encoding="utf-8").split()
    return frozenset(names) - {"Factory"}


def check_timezone(name: str) -> str:
    """Accept only an IANA name such as Asia/Kolkata.

    Raises:
        ValueError: for any other string, for example "localtime" or a file path.
    """
    if name not in known_timezones():
        raise ValueError("unknown timezone")
    return name


# 24-hour "HH:MM". Seconds are refused, not rounded, so the stored value is what the user picked.
CueTime = Annotated[str, StringConstraints(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
Timezone = Annotated[str, AfterValidator(check_timezone)]
SessionMinutes = Literal[5, 10]


class TrainingSettingsBody(BaseModel):
    """Body of `PUT /training-settings` and answer of both routes."""

    model_config = ConfigDict(extra="forbid")

    # Local time of the daily reminder, in `timezone`.
    cue_time: CueTime
    session_minutes: SessionMinutes
    # Training days per week. The setup screen offers 3, 4 and 5.
    weekly_target: int = Field(ge=1, le=7)
    timezone: Timezone


@router.get(
    "/training-settings",
    responses={404: {"description": "Setup not done"}},
)
async def get_training_settings(user: CurrentUser, db: Db) -> TrainingSettingsBody:
    """Return the user's training settings.

    Raises:
        HTTPException: 404 when the user has not finished setup.
    """
    result = await db.execute(
        select(
            TrainingSettings.cue_time,
            TrainingSettings.session_minutes,
            TrainingSettings.weekly_target,
            User.timezone,
        )
        .join(User, User.id == TrainingSettings.user_id)
        .where(TrainingSettings.user_id == user.user_id)
    )
    row = result.one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Setup not done")
    return TrainingSettingsBody(
        cue_time=row.cue_time.strftime("%H:%M"),
        session_minutes=cast(SessionMinutes, row.session_minutes),
        weekly_target=row.weekly_target,
        timezone=row.timezone,
    )


@router.put("/training-settings")
async def put_training_settings(
    body: TrainingSettingsBody,
    user: CurrentUser,
    db: Db,
    cache: TodayCacheDep,
    background: BackgroundTasks,
) -> TrainingSettingsBody:
    """Save the user's training settings and timezone. A second call replaces the first.

    `cue_time` is "HH:MM" in 24-hour form. A value with seconds gets a 422. The cached
    session is dropped after the commit: a new timezone can change the local day.
    """
    hours, minutes = body.cue_time.split(":")
    values = {
        "cue_time": time(int(hours), int(minutes)),
        "session_minutes": body.session_minutes,
        "weekly_target": body.weekly_target,
    }
    # One request is one transaction (`get_db`), so both writes land together.
    await db.execute(
        insert(TrainingSettings)
        .values(user_id=user.user_id, **values)
        .on_conflict_do_update(
            index_elements=["user_id"],
            set_={**values, "updated_at": func.now()},
        )
    )
    await db.execute(update(User).where(User.id == user.user_id).values(timezone=body.timezone))
    background.add_task(cache.drop, user.user_id)
    return body
