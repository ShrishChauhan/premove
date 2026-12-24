"""Public sign-in routes: Lichess OAuth with PKCE, no scopes, no stored Lichess token."""

import logging
import secrets
from typing import Annotated
from urllib.parse import urlencode
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import func, insert, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.auth.lichess import (
    LichessAccount,
    LichessError,
    exchange_code,
    get_lichess_client,
    read_account,
    revoke_token,
)
from premove.auth.pkce import challenge_s256, make_state, make_verifier
from premove.auth.sessions import create_session, set_session_cookie
from premove.db.models import LinkedAccount, User
from premove.db.session import Db
from premove.settings import Settings, get_settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/lichess")

# Holds "<provider>.<state>.<verifier>" between start and callback. No part contains a dot.
# Lichess and Google share it. Each callback refuses the other provider's cookie.
# The __Host- name needs Secure and Path=/, like the session cookie.
OAUTH_COOKIE = "__Host-premove_oauth"
OAUTH_COOKIE_LOCAL = "premove_oauth"
OAUTH_COOKIE_MAX_AGE_S = 600
PROVIDER = "lichess"

SettingsDep = Annotated[Settings, Depends(get_settings)]


class SignInFailed(Exception):
    """The callback cannot finish: Lichess said no, or the state does not match."""


def oauth_cookie_name(settings: Settings) -> str:
    """Return the OAuth state cookie name: prefixed when cookies are Secure."""
    return OAUTH_COOKIE if settings.cookie_secure else OAUTH_COOKIE_LOCAL


def callback_url(settings: Settings) -> str:
    """Return the callback URL on the web origin. The web app rewrites `/api` to the API."""
    return f"{settings.app_url}/api/auth/lichess/callback"


@router.get("/start", status_code=status.HTTP_302_FOUND)
async def start(settings: SettingsDep, age_confirmed: bool = False) -> RedirectResponse:
    """Send the browser to the Lichess consent screen.

    The sign-in form sends `age_confirmed=true` once the user ticks "I am 18 or older".
    Without it, redirect home to `?signin=age` and set no cookie.
    """
    if not age_confirmed:
        return RedirectResponse(f"{settings.app_url}/?signin=age", status.HTTP_302_FOUND)
    state, verifier = make_state(), make_verifier()
    query = urlencode(
        {
            "response_type": "code",
            "client_id": settings.lichess_client_id,
            "redirect_uri": callback_url(settings),
            "code_challenge_method": "S256",
            "code_challenge": challenge_s256(verifier),
            "state": state,
        }
    )
    response = RedirectResponse(f"{settings.lichess_url}/oauth?{query}", status.HTTP_302_FOUND)
    set_oauth_cookie(response, settings, PROVIDER, state, verifier)
    return response


@router.get("/callback", status_code=status.HTTP_302_FOUND)
async def callback(
    request: Request,
    db: Db,
    settings: SettingsDep,
    lichess: Annotated[httpx.AsyncClient, Depends(get_lichess_client)],
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """Finish sign-in: check the state, read the account, link it, start our session.

    Every failure redirects to `?signin=failed` and writes no rows. The state cookie
    comes only from a start with the 18+ tick, so success records `age_confirmed_at`
    the first time.
    """
    response: RedirectResponse
    try:
        code, verifier = check_state(
            request.cookies.get(oauth_cookie_name(settings)), PROVIDER, state, code, error
        )
        token = await exchange_code(
            lichess,
            code=code,
            verifier=verifier,
            redirect_uri=callback_url(settings),
            client_id=settings.lichess_client_id,
        )
        try:
            account = await read_account(lichess, token)
        finally:
            # We need the identity only. Drop the token at Lichess too.
            await revoke_token(lichess, token)
        if account.disabled:
            raise SignInFailed("account disabled")
        user_id = await link_account(db, account)
        await confirm_age(db, user_id)
        session_token = await create_session(db, user_id)
    except (SignInFailed, LichessError) as exc:
        # The class name only. Messages never hold codes or tokens, but stay safe.
        logger.warning("Lichess sign-in failed: %s", type(exc).__name__)
        response = RedirectResponse(f"{settings.app_url}/?signin=failed", status.HTTP_302_FOUND)
    else:
        response = RedirectResponse(settings.app_url, status.HTTP_302_FOUND)
        set_session_cookie(response, session_token, settings)
    # Every outcome clears the cookie, so a state works once.
    clear_oauth_cookie(response, settings)
    return response


async def find_linked_user(db: AsyncConnection, provider_user_id: str) -> UUID | None:
    """Return the user linked to a Lichess id, or None."""
    query = select(LinkedAccount.user_id).where(
        LinkedAccount.provider == PROVIDER, LinkedAccount.provider_user_id == provider_user_id
    )
    user_id: UUID | None = (await db.execute(query)).scalar_one_or_none()
    return user_id


async def link_account(db: AsyncConnection, account: LichessAccount) -> UUID:
    """Return the user for a Lichess account. Create the user on first sign-in.

    Two first sign-ins can race. The loser's linked account insert hits the unique
    key and stores nothing. Its spare user row rolls back with the savepoint, and
    it uses the winner's user.
    """
    # Lichess ids are the lowercase username. Lowercase anyway, so case never splits a user.
    provider_user_id = account.id.lower()
    user_id = await find_linked_user(db, provider_user_id)
    if user_id is not None:
        await db.execute(
            update(LinkedAccount)
            .where(
                LinkedAccount.provider == PROVIDER,
                LinkedAccount.provider_user_id == provider_user_id,
            )
            .values(username=account.username)
        )
        return user_id

    savepoint = await db.begin_nested()
    new_user_id: UUID = (
        await db.execute(insert(User).values(display_name=account.username).returning(User.id))
    ).scalar_one()
    linked = await db.execute(
        pg_insert(LinkedAccount)
        .values(
            user_id=new_user_id,
            provider=PROVIDER,
            provider_user_id=provider_user_id,
            username=account.username,
        )
        # The Lichess key is a partial index, so the conflict target names its WHERE.
        # Literal SQL: with a bind parameter, Postgres cannot match the index in a generic plan.
        .on_conflict_do_nothing(
            index_elements=["provider", "provider_user_id"],
            index_where=text("provider = 'lichess'"),
        )
        .returning(LinkedAccount.user_id)
    )
    if linked.scalar_one_or_none() is not None:
        await savepoint.commit()
        return new_user_id
    await savepoint.rollback()
    winner = await find_linked_user(db, provider_user_id)
    if winner is None:
        raise RuntimeError("linked account vanished after a conflict")
    return winner


async def confirm_age(db: AsyncConnection, user_id: UUID) -> None:
    """Record the 18+ tick the first time. Later sign-ins keep the first time.

    The state cookie comes only from a start with the tick, so every callback that
    reaches this point had it.
    """
    await db.execute(
        update(User)
        .where(User.id == user_id, User.age_confirmed_at.is_(None))
        .values(age_confirmed_at=func.now())
    )


def set_oauth_cookie(
    response: Response, settings: Settings, provider: str, state: str, verifier: str
) -> None:
    """Store the provider, state and PKCE verifier until the callback."""
    # Lax, not Strict: Strict would drop the cookie on the redirect back from the provider.
    response.set_cookie(
        oauth_cookie_name(settings),
        f"{provider}.{state}.{verifier}",
        max_age=OAUTH_COOKIE_MAX_AGE_S,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def check_state(
    cookie: str | None, provider: str, state: str | None, code: str | None, error: str | None
) -> tuple[str, str]:
    """Return the code and verifier if the callback belongs to this browser's start.

    Raises:
        SignInFailed: The provider sent an error, the code, state or cookie is wrong,
            or the cookie comes from the other provider's start.
    """
    if error is not None or code is None or state is None or cookie is None:
        raise SignInFailed("missing code, state or cookie")
    saved_provider, _, rest = cookie.partition(".")
    if saved_provider != provider:
        raise SignInFailed("cookie from another provider")
    saved_state, _, verifier = rest.partition(".")
    # Bytes, because compare_digest rejects non-ASCII strings.
    if not verifier or not secrets.compare_digest(saved_state.encode(), state.encode()):
        raise SignInFailed("state mismatch")
    return code, verifier


def clear_oauth_cookie(response: Response, settings: Settings) -> None:
    """Drop the state cookie, so a state works once."""
    response.delete_cookie(
        oauth_cookie_name(settings),
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )
