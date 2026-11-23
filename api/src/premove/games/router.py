"""Routes for the user's stored games: which still need analysis."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select

from premove.auth.dependencies import CurrentUser
from premove.db.models import Game, LinkedAccount
from premove.db.session import Db
from premove.importer.store import PostgresGameStore

router = APIRouter(prefix="/games", tags=["games"])

DEFAULT_PENDING = 10
MAX_PENDING = 20


class PendingGame(BaseModel):
    """One stored game that has no analysis yet."""

    id: UUID
    # The account owner's side.
    color: Literal["white", "black"]
    played_at: datetime
    # The raw Lichess export line. The browser parses it with chess-core, as the report does.
    export: str


@router.get(
    "/pending",
    summary="List games that need analysis",
    description=(
        "Returns the user's stored games with no analysis yet, newest first, "
        "each with its raw export line."
    ),
)
async def list_pending(
    user: CurrentUser,
    db: Db,
    limit: Annotated[int, Query(ge=1, le=MAX_PENDING)] = DEFAULT_PENDING,
) -> list[PendingGame]:
    """Return up to `limit` games of the user's linked accounts with `analyzed_at` unset.

    The partial index `ix_games_pending` serves the query. The export lines come in one read.
    """
    result = await db.execute(
        select(Game.id, Game.color, Game.played_at, Game.game_key)
        .where(
            Game.analyzed_at.is_(None),
            Game.linked_account_id.in_(
                select(LinkedAccount.id).where(LinkedAccount.user_id == user.user_id)
            ),
        )
        .order_by(Game.played_at.desc(), Game.id)
        .limit(limit)
    )
    games = result.all()
    exports = await PostgresGameStore(db).get_many([game.game_key for game in games])
    # The sync writes a game and its export in one transaction, so every key is found.
    return [
        PendingGame(
            id=game.id, color=game.color, played_at=game.played_at, export=exports[game.game_key]
        )
        for game in games
    ]
