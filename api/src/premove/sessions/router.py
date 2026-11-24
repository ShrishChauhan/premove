"""Session routes: today's training session for the signed-in user."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status

from premove.auth.dependencies import CurrentUser
from premove.db.session import Db
from premove.sessions.cache import TodayCacheDep
from premove.sessions.schemas import TodaySession
from premove.sessions.today import SetupMissing, local_day, today_session

router = APIRouter(prefix="/sessions", tags=["sessions"])


def utc_now() -> datetime:
    """The current instant. Tests override it to fix the user's local day."""
    return datetime.now(UTC)


Now = Annotated[datetime, Depends(utc_now)]


@router.get("/today", responses={409: {"description": "Setup not done"}})
async def get_today(
    user: CurrentUser, db: Db, now: Now, cache: TodayCacheDep, background: BackgroundTasks
) -> TodaySession:
    """Return today's session. The first call of the user's local day builds and saves it.

    A cached entry for the same local day answers with no session query. The empty
    case is not cached, so the next open after an import builds. The entry is stored
    in a background task, which runs after `get_db` commits the row.

    Raises:
        HTTPException: 409 when the user has not finished setup.
    """
    cached = await cache.get(user.user_id)
    if cached is not None and local_day(cached.timezone, now) == cached.day:
        return cached
    try:
        entry = await today_session(db, user.user_id, now)
    except SetupMissing as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    if entry.status != "empty":
        background.add_task(cache.put, user.user_id, entry)
    return entry
