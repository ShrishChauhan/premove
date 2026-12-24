"""Browser import: the browser fetches the user's games and uploads the raw lines.

Lichess lines go to `/games/import`, Chess.com archive games to `/games/import/chesscom`.
Each user's fetch comes from their own IP, so the server makes no Lichess or Chess.com call.
"""

import math
from collections.abc import AsyncIterator, Iterable
from datetime import datetime, timedelta
from typing import ClassVar

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from premove.auth.dependencies import CurrentUser
from premove.db.models import LinkedAccount
from premove.db.session import Db
from premove.games.schemas import ImportPlan, ImportResult, ImportUpload
from premove.importer.chesscom import chesscom_row
from premove.importer.sync import (
    PROVIDER,
    AccountToSync,
    RowReader,
    game_row,
    import_lines,
    max_for,
    since_for,
)
from premove.profile.router import LimitedBodyRoute
from premove.sessions.guest import convert_guest_uploads, lock_user
from premove.sessions.router import Now

# A second import this soon after the last one is refused. Every app open asks for one.
IMPORT_COOLDOWN = timedelta(minutes=5)

CHESSCOM = "chesscom"
# The site name in error messages.
SITE_NAMES = {PROVIDER: "Lichess", CHESSCOM: "Chess.com"}
# Reads one uploaded line of each site.
ROW_READERS: dict[str, RowReader] = {PROVIDER: game_row, CHESSCOM: chesscom_row}

COOLDOWN_ERROR = {
    "description": "The last import is under 5 minutes old. Retry-After gives seconds."
}
ERRORS: dict[int | str, dict[str, str]] = {
    404: {"description": "The user has no linked Lichess account"},
    429: COOLDOWN_ERROR,
}
CHESSCOM_ERRORS: dict[int | str, dict[str, str]] = {
    404: {"description": "The user has no linked Chess.com account"},
    429: COOLDOWN_ERROR,
}


class ImportRoute(LimitedBodyRoute):
    """Caps an import upload at 8 MiB: 200 export lines of about 40 KB each."""

    max_body_bytes: ClassVar[int] = 8 * 1024 * 1024


router = APIRouter(prefix="/games", tags=["games"], route_class=ImportRoute)


async def _ready_account(
    db: Db, user: CurrentUser, now: datetime, provider: str, *, lock: bool
) -> AccountToSync:
    """Read the user's account on the provider. Refuse with 404 when none, 429 during the cooldown.

    With `lock`, the row stays locked to the end of the request, so two uploads run one
    after the other and the second sees the first one's `last_synced_at`.
    """
    query = select(
        LinkedAccount.id,
        LinkedAccount.username,
        LinkedAccount.provider_user_id,
        LinkedAccount.last_synced_at,
    ).where(LinkedAccount.user_id == user.user_id, LinkedAccount.provider == provider)
    if lock:
        query = query.with_for_update()
    row = (await db.execute(query)).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No linked {SITE_NAMES[provider]} account")
    account = AccountToSync(*row)
    if account.last_synced_at is not None:
        wait = account.last_synced_at + IMPORT_COOLDOWN - now
        if wait > timedelta(0):
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Imported less than 5 minutes ago",
                headers={"Retry-After": str(math.ceil(wait.total_seconds()))},
            )
    return account


@router.get(
    "/import",
    summary="Plan a browser import",
    description="Returns the Lichess export window for the browser's next import.",
    responses=ERRORS,
)
async def import_plan(user: CurrentUser, db: Db, now: Now) -> ImportPlan:
    """Return the username, the export start and the game cap of the user's Lichess account."""
    return await _plan(db, user, now, PROVIDER)


@router.post(
    "/import",
    status_code=status.HTTP_201_CREATED,
    summary="Upload Lichess export lines",
    description=(
        "Stores the new games among the uploaded export lines and moves the last import time, "
        "also for an empty list."
    ),
    responses=ERRORS,
)
async def upload_lines(body: ImportUpload, user: CurrentUser, db: Db, now: Now) -> ImportResult:
    """Import the lines in the request transaction, then convert waiting guest uploads.

    The today cache stays. New games change no session until their analysis upload,
    which drops the cache. A converted guest session is never today's session.
    """
    done = await _upload(db, user, now, PROVIDER, body)
    await convert_guest_uploads(db, user.user_id)
    return done


@router.get(
    "/import/chesscom",
    summary="Plan a Chess.com browser import",
    description="Returns the archive window for the browser's next Chess.com import.",
    responses=CHESSCOM_ERRORS,
)
async def chesscom_import_plan(user: CurrentUser, db: Db, now: Now) -> ImportPlan:
    """Return the username, the start and the game cap of the user's Chess.com account."""
    return await _plan(db, user, now, CHESSCOM)


@router.post(
    "/import/chesscom",
    status_code=status.HTTP_201_CREATED,
    summary="Upload Chess.com archive games",
    description=(
        "Stores the new games among the uploaded archive games, one JSON game per line, "
        "and moves the last import time, also for an empty list."
    ),
    responses=CHESSCOM_ERRORS,
)
async def upload_chesscom_games(
    body: ImportUpload, user: CurrentUser, db: Db, now: Now
) -> ImportResult:
    """Import the games in the request transaction, then convert waiting guest uploads."""
    done = await _upload(db, user, now, CHESSCOM, body)
    await convert_guest_uploads(db, user.user_id)
    return done


async def _plan(db: Db, user: CurrentUser, now: datetime, provider: str) -> ImportPlan:
    account = await _ready_account(db, user, now, provider, lock=False)
    since = since_for(account)
    return ImportPlan(
        username=account.username,
        since_ms=None if since is None else int(since.timestamp() * 1000),
        max=max_for(account),
    )


async def _upload(
    db: Db, user: CurrentUser, now: datetime, provider: str, body: ImportUpload
) -> ImportResult:
    # The user before the linked account, the order an account deletion locks them in.
    await lock_user(db, user.user_id)
    account = await _ready_account(db, user, now, provider, lock=True)
    done = await import_lines(
        db,
        account,
        _stream(body.lines),
        now=now,
        provider=provider,
        read_row=ROW_READERS[provider],
    )
    return ImportResult(new_games=done.new_games, skipped=done.skipped)


async def _stream(lines: Iterable[str]) -> AsyncIterator[str]:
    for line in lines:
        yield line
