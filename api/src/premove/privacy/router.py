"""Signed-in privacy routes: delete the account, download the data."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse

from premove.auth.dependencies import CurrentUser
from premove.auth.sessions import clear_session_cookie
from premove.db.session import Db
from premove.privacy.store import delete_user, export_user
from premove.sessions.cache import TodayCacheDep
from premove.settings import Settings, get_settings

router = APIRouter()

SettingsDep = Annotated[Settings, Depends(get_settings)]


def require_app_origin(request: Request, settings: SettingsDep) -> None:
    """Allow the request only from the web app's own origin.

    Deletion cannot be undone, so it checks `Origin` on top of the SameSite cookie.
    Browsers send `Origin` on every form POST, and the web proxy forwards it unchanged.

    Raises:
        HTTPException: 403 when `Origin` is missing or is not `app_url`.
    """
    if request.headers.get("origin") != settings.app_url.rstrip("/"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Request origin not allowed.")


@router.post(
    "/me/delete",
    status_code=status.HTTP_303_SEE_OTHER,
    dependencies=[Depends(require_app_origin)],
)
async def delete_account(
    user: CurrentUser, db: Db, cache: TodayCacheDep, settings: SettingsDep
) -> RedirectResponse:
    """Delete the account and all its data, drop the cookie and send the browser home.

    Redirects to `{app_url}/?deleted=1`. Returns 401 when signed out, and 403 when the
    `Origin` header is missing or is not the web app.
    """
    await delete_user(db, user.user_id)
    # After the delete: a Valkey error only logs, so it cannot undo the delete.
    await cache.drop(user.user_id)
    # 303, so the browser follows a form POST with a GET.
    home = f"{settings.app_url.rstrip('/')}/?deleted=1"
    response = RedirectResponse(home, status_code=status.HTTP_303_SEE_OTHER)
    clear_session_cookie(response, settings)
    return response


@router.get("/me/export")
async def export_data(user: CurrentUser, db: Db) -> JSONResponse:
    """Download the user's data as a JSON file, one key per table.

    Leaves out engine analysis, raw Lichess game lines, token hashes and push keys.
    Returns 401 when signed out. No CORS header is set, so other sites cannot read it.
    """
    body = await export_user(db, user.user_id)
    day = datetime.now(UTC).date().isoformat()
    disposition = f"attachment; filename=premove-export-{day}.json"
    return JSONResponse(body, headers={"Content-Disposition": disposition})
