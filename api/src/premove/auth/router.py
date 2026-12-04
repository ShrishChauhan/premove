"""Signed-in routes of the auth module: who am I, and sign-out."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from premove.auth.dependencies import CurrentUser
from premove.auth.sessions import clear_session_cookie, delete_session
from premove.db.session import Db
from premove.settings import Settings, get_settings

router = APIRouter()


class Me(BaseModel):
    """Body of `GET /me`."""

    user_id: UUID
    # The Lichess username, or the display name if no account is linked.
    username: str | None
    # Set for Google users. The web app shows it when there is no username.
    email: str | None


@router.get("/me")
async def me(user: CurrentUser) -> Me:
    """Return the signed-in user."""
    return Me(
        user_id=user.user_id,
        username=user.lichess_username or user.display_name,
        email=user.email,
    )


@router.post("/auth/sign-out", status_code=status.HTTP_303_SEE_OTHER)
async def sign_out(
    user: CurrentUser, db: Db, settings: Annotated[Settings, Depends(get_settings)]
) -> RedirectResponse:
    """End the session, drop the cookie and send the browser to the web app."""
    await delete_session(db, user.session_id)
    # 303, so the browser follows a form POST with a GET.
    response = RedirectResponse(settings.app_url, status_code=status.HTTP_303_SEE_OTHER)
    clear_session_cookie(response, settings)
    return response
