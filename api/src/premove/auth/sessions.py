"""Our own sign-in sessions: a random token in a cookie, its hash in `auth_sessions`."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import Response
from sqlalchemy import delete, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import AuthSession, LinkedAccount, User
from premove.settings import Settings

# Browsers accept a __Host- cookie only with Secure, Path=/ and no Domain. Local
# dev runs on http, so it uses the plain name.
SESSION_COOKIE = "__Host-premove_session"
SESSION_COOKIE_LOCAL = "premove_session"
SESSION_DAYS = 30
SESSION_LIFETIME = timedelta(days=SESSION_DAYS)
# Renew a session once it is a day old, so a busy user costs one write a day.
RENEW_AFTER = timedelta(days=1)


@dataclass(frozen=True)
class SessionUser:
    """A live session and its user."""

    session_id: UUID
    user_id: UUID
    expires_at: datetime
    display_name: str | None
    # None if the user has no Lichess account linked.
    lichess_username: str | None
    # Written by Google sign-in only. None for Lichess users.
    email: str | None


def hash_token(token: str) -> bytes:
    """Return the SHA-256 of a session token, as stored in `auth_sessions`."""
    return hashlib.sha256(token.encode()).digest()


async def create_session(db: AsyncConnection, user_id: UUID) -> str:
    """Store a new session for a user.

    Returns:
        The raw token for the cookie. Only its hash is stored.
    """
    token = secrets.token_urlsafe(32)
    await db.execute(
        insert(AuthSession).values(
            user_id=user_id,
            token_hash=hash_token(token),
            expires_at=datetime.now(UTC) + SESSION_LIFETIME,
        )
    )
    return token


async def load_session(db: AsyncConnection, token: str) -> SessionUser | None:
    """Return the unexpired session for a token, or None."""
    query = (
        select(
            AuthSession.id,
            AuthSession.user_id,
            AuthSession.expires_at,
            User.display_name,
            LinkedAccount.username,
            User.email,
        )
        .join(User, User.id == AuthSession.user_id)
        .outerjoin(
            LinkedAccount,
            (LinkedAccount.user_id == User.id) & (LinkedAccount.provider == "lichess"),
        )
        .where(AuthSession.token_hash == hash_token(token))
        .where(AuthSession.expires_at > datetime.now(UTC))
    )
    row = (await db.execute(query)).first()
    return None if row is None else SessionUser(*row)


async def renew_session(db: AsyncConnection, session: SessionUser) -> bool:
    """Push the expiry to a full lifetime from now, at most once a day.

    Returns:
        True if the session was renewed, so the cookie needs a new Max-Age.
    """
    now = datetime.now(UTC)
    if session.expires_at > now + SESSION_LIFETIME - RENEW_AFTER:
        return False
    await db.execute(
        update(AuthSession)
        .where(AuthSession.id == session.session_id)
        .values(expires_at=now + SESSION_LIFETIME)
    )
    return True


async def delete_session(db: AsyncConnection, session_id: UUID) -> None:
    """Delete a session. Its cookie stops working at once."""
    await db.execute(delete(AuthSession).where(AuthSession.id == session_id))


def session_cookie_name(settings: Settings) -> str:
    """Return the session cookie name: prefixed when cookies are Secure."""
    return SESSION_COOKIE if settings.cookie_secure else SESSION_COOKIE_LOCAL


def set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    """Put the session token in an httpOnly cookie for the full session lifetime."""
    response.set_cookie(
        session_cookie_name(settings),
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    """Tell the browser to drop the session cookie."""
    response.delete_cookie(
        session_cookie_name(settings),
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )
