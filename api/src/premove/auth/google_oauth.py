"""Public sign-in routes: Google OAuth with PKCE, scope `openid email`, no stored token.

Same shape as the Lichess flow in `oauth.py`. The identity lives in `users.google_sub`,
not in `linked_accounts`, which holds games sources only.
"""

import logging
from typing import Annotated
from urllib.parse import urlencode
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.auth.google import (
    SCOPE,
    GoogleAccount,
    GoogleError,
    exchange_code,
    get_google_client,
    read_account,
)
from premove.auth.oauth import (
    SignInFailed,
    check_state,
    clear_oauth_cookie,
    confirm_age,
    oauth_cookie_name,
    set_oauth_cookie,
)
from premove.auth.pkce import challenge_s256, make_state, make_verifier
from premove.auth.sessions import create_session, set_session_cookie
from premove.db.models import User
from premove.db.session import Db
from premove.settings import Settings, get_settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/google")

PROVIDER = "google"

SettingsDep = Annotated[Settings, Depends(get_settings)]


def callback_url(settings: Settings) -> str:
    """Return the callback URL on the web origin. The web app rewrites `/api` to the API."""
    return f"{settings.app_url}/api/auth/google/callback"


@router.get("/start", status_code=status.HTTP_302_FOUND)
async def start(settings: SettingsDep, age_confirmed: bool = False) -> RedirectResponse:
    """Send the browser to the Google consent screen.

    Without `age_confirmed=true`, redirect home to `?signin=age`. While the Google client
    id or secret is the placeholder, redirect to `?signin=unavailable`. Neither sets a cookie.
    """
    if not age_confirmed:
        return RedirectResponse(f"{settings.app_url}/?signin=age", status.HTTP_302_FOUND)
    if not settings.google_enabled:
        return RedirectResponse(f"{settings.app_url}/?signin=unavailable", status.HTTP_302_FOUND)
    state, verifier = make_state(), make_verifier()
    query = urlencode(
        {
            "response_type": "code",
            "client_id": settings.google_client_id,
            "redirect_uri": callback_url(settings),
            "scope": SCOPE,
            "code_challenge_method": "S256",
            "code_challenge": challenge_s256(verifier),
            "state": state,
        }
    )
    response = RedirectResponse(f"{settings.google_auth_url}?{query}", status.HTTP_302_FOUND)
    set_oauth_cookie(response, settings, PROVIDER, state, verifier)
    return response


@router.get("/callback", status_code=status.HTTP_302_FOUND)
async def callback(
    request: Request,
    db: Db,
    settings: SettingsDep,
    google: Annotated[httpx.AsyncClient, Depends(get_google_client)],
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Finish sign-in: check the state, read the account, find or create the user.

    Every failure redirects to `?signin=failed` and writes no rows. An unverified email
    fails. The Google token is used once and never stored.
    """
    response: RedirectResponse
    try:
        code, verifier = check_state(
            request.cookies.get(oauth_cookie_name(settings)), PROVIDER, state, code, error
        )
        token = await exchange_code(
            google,
            token_url=settings.google_token_url,
            code=code,
            verifier=verifier,
            redirect_uri=callback_url(settings),
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
        )
        account = await read_account(google, settings.google_userinfo_url, token)
        if not account.email_verified:
            raise SignInFailed("email not verified")
        user_id = await link_google(db, account)
        await confirm_age(db, user_id)
        session_token = await create_session(db, user_id)
    except (SignInFailed, GoogleError) as exc:
        # The class name only. Messages never hold codes, tokens or emails, but stay safe.
        logger.warning("Google sign-in failed: %s", type(exc).__name__)
        response = RedirectResponse(f"{settings.app_url}/?signin=failed", status.HTTP_302_FOUND)
    else:
        response = RedirectResponse(settings.app_url, status.HTTP_302_FOUND)
        set_session_cookie(response, session_token, settings)
    # Every outcome clears the cookie, so a state works once.
    clear_oauth_cookie(response, settings)
    return response


async def find_google_user(db: AsyncConnection, sub: str) -> UUID | None:
    """Return the user with this Google account id, or None."""
    query = select(User.id).where(User.google_sub == sub)
    user_id: UUID | None = (await db.execute(query)).scalar_one_or_none()
    return user_id


async def link_google(db: AsyncConnection, account: GoogleAccount) -> UUID:
    """Return the user for a Google account. Create the user on first sign-in.

    Matches on `sub` only, never on email: an address can move to another person.
    Two first sign-ins can race. The loser's insert hits the unique key and stores
    nothing, and it uses the winner's user.
    """
    user_id = await find_google_user(db, account.sub)
    if user_id is None:
        inserted = await db.execute(
            pg_insert(User)
            .values(google_sub=account.sub)
            .on_conflict_do_nothing(index_elements=["google_sub"])
            .returning(User.id)
        )
        user_id = inserted.scalar_one_or_none() or await find_google_user(db, account.sub)
        if user_id is None:
            raise RuntimeError("Google user vanished after a conflict")
    await _store_email(db, user_id, account.email.lower())
    return user_id


async def _store_email(db: AsyncConnection, user_id: UUID, email: str) -> None:
    """Store Google's current email, or NULL when another user already holds it."""
    held = select(User.id).where(User.email == email, User.id != user_id)
    held_by_other = (await db.execute(held)).first() is not None
    await db.execute(
        update(User).where(User.id == user_id).values(email=None if held_by_other else email)
    )
