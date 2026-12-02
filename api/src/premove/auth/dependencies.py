"""Auth dependencies that protect module routers."""

from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response, status

from premove.auth.sessions import (
    SessionUser,
    load_session,
    renew_session,
    session_cookie_name,
    set_session_cookie,
)
from premove.db.session import Db
from premove.settings import Settings, get_settings


async def require_user(
    request: Request,
    response: Response,
    db: Db,
    settings: Annotated[Settings, Depends(get_settings)],
) -> SessionUser:
    """Return the signed-in user from the session cookie.

    A session at least a day old is renewed, and the cookie is sent again with a
    fresh Max-Age.

    Raises:
        HTTPException: 401 when the cookie is missing, unknown or expired.
    """
    token = request.cookies.get(session_cookie_name(settings))
    session = None if token is None else await load_session(db, token)
    if token is None or session is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not signed in")
    if await renew_session(db, session):
        set_session_cookie(response, token, settings)
    return session


CurrentUser = Annotated[SessionUser, Depends(require_user)]
