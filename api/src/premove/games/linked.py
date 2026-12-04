"""The user's linked accounts: list them, and link a Chess.com username.

The server makes no Chess.com call. The browser checks that the name exists before the PUT.
A Chess.com name needs no proof, so two users may link the same public player.
"""

from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from sqlalchemy import delete, insert, select, update

from premove.auth.dependencies import CurrentUser
from premove.db.models import GameExport, LinkedAccount
from premove.db.session import Db
from premove.games.schemas import ChesscomLink, LinkedAccountOut
from premove.importer.store import game_key
from premove.sessions.cache import TodayCacheDep

CHESSCOM = "chesscom"

router = APIRouter(prefix="/linked-accounts", tags=["games"])


@router.get(
    "",
    summary="List linked accounts",
    description="Returns the site and username of each account linked to the user.",
)
async def list_linked(user: CurrentUser, db: Db) -> list[LinkedAccountOut]:
    """Return the user's linked accounts, oldest first."""
    rows = await db.execute(
        select(LinkedAccount.provider, LinkedAccount.username)
        .where(LinkedAccount.user_id == user.user_id)
        .order_by(LinkedAccount.created_at, LinkedAccount.id)
    )
    return [LinkedAccountOut(provider=row.provider, username=row.username) for row in rows]


@router.put(
    "/chesscom",
    summary="Link a Chess.com username",
    description=(
        "Links the username, or keeps the link when the name only changes case. "
        "A different name replaces the link and removes the old name's games."
    ),
    responses={409: {"description": "The user has a Lichess account. Both sites come later."}},
)
async def link_chesscom(
    body: ChesscomLink,
    user: CurrentUser,
    db: Db,
    cache: TodayCacheDep,
    background: BackgroundTasks,
) -> LinkedAccountOut:
    """Link the name. A new name deletes the old row, so its games and analyses cascade.

    Raises:
        HTTPException: 409 for a user with a Lichess account (Decision 2 of the plan).
    """
    rows = (
        await db.execute(
            select(LinkedAccount.id, LinkedAccount.provider, LinkedAccount.provider_user_id)
            .where(LinkedAccount.user_id == user.user_id)
            .with_for_update()
        )
    ).all()
    if any(row.provider != CHESSCOM for row in rows):
        raise HTTPException(status.HTTP_409_CONFLICT, "Linking a second site comes later.")
    name_id = body.username.lower()
    old = rows[0] if rows else None
    if old is not None and old.provider_user_id == name_id:
        # Same player. Only the display case may change. The games stay.
        await db.execute(
            update(LinkedAccount).where(LinkedAccount.id == old.id).values(username=body.username)
        )
        return LinkedAccountOut(provider=CHESSCOM, username=body.username)
    if old is not None:
        # game_exports has no foreign key. Its keys carry the account id (`game_key`).
        prefix = game_key(CHESSCOM, "", old.id)
        await db.execute(delete(GameExport).where(GameExport.key.startswith(prefix)))
        await db.execute(delete(LinkedAccount).where(LinkedAccount.id == old.id))
        # The cached session may hold items from the removed games.
        background.add_task(cache.drop, user.user_id)
    await db.execute(
        insert(LinkedAccount).values(
            user_id=user.user_id,
            provider=CHESSCOM,
            provider_user_id=name_id,
            username=body.username,
        )
    )
    return LinkedAccountOut(provider=CHESSCOM, username=body.username)
