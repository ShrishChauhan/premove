"""Session routes: today's training session for the signed-in user."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from premove.auth.dependencies import CurrentUser
from premove.db.session import Db
from premove.sessions.schemas import TodaySession
from premove.sessions.today import SetupMissing, today_session

router = APIRouter(prefix="/sessions", tags=["sessions"])


def utc_now() -> datetime:
    """The current instant. Tests override it to fix the user's local day."""
    return datetime.now(UTC)


Now = Annotated[datetime, Depends(utc_now)]


@router.get("/today", responses={409: {"description": "Setup not done"}})
async def get_today(user: CurrentUser, db: Db, now: Now) -> TodaySession:
    """Return today's session. The first call of the user's local day builds and saves it.

    Raises:
        HTTPException: 409 when the user has not finished setup.
    """
    try:
        return await today_session(db, user.user_id, now)
    except SetupMissing as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
