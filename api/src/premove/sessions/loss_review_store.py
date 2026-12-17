"""Loss review reads and the offer log (row G13).

Each function runs inside the caller's transaction and filters by the caller's user id.
"""

from datetime import date
from uuid import UUID

from sqlalchemy import exists, insert, select
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import Event, Game, LinkedAccount
from premove.db.models import TrainingSession as Session
from premove.sessions.loss_review import EVENT, critical_moments, review_arm, review_key
from premove.sessions.store import recent_moves


async def own_loss(conn: AsyncConnection, user_id: UUID, game_id: UUID) -> bool:
    """Whether the game is the user's analyzed loss."""
    statement = select(
        exists()
        .where(LinkedAccount.id == Game.linked_account_id)
        .where(
            Game.id == game_id,
            LinkedAccount.user_id == user_id,
            Game.analyzed_at.is_not(None),
            Game.result == "loss",
        )
    )
    found: bool = (await conn.execute(statement)).scalar_one()
    return found


async def loss_offer(
    conn: AsyncConnection, user_id: UUID, game_id: UUID, day: date, flag: bool
) -> bool:
    """Logs the offer of a review of the user's newest game, a loss. Returns whether it shows.

    No offer once the game's review is completed, or when the game has no critical moment.
    Else the first call per game logs `loss_review_offer` in both arms and with the flag
    off. The offer shows only with the flag on, in the review arm.
    """
    if await _reviewed(conn, user_id, game_id):
        return False
    moves = (await recent_moves(conn, user_id)).moves
    moments = critical_moments(move for move in moves if move.game_id == game_id)
    if not moments:
        return False
    arm = review_arm(user_id)
    shown = flag and arm == "review"
    if not await _logged(conn, user_id, game_id):
        props = {
            "day": day.isoformat(),
            "arm": arm,
            "flag": flag,
            "shown": shown,
            "game_id": str(game_id),
            "ply": moments[0].ply,
        }
        await conn.execute(insert(Event).values(user_id=user_id, name=EVENT, props=props))
    return shown


async def _reviewed(conn: AsyncConnection, user_id: UUID, game_id: UUID) -> bool:
    statement = select(
        exists().where(
            Session.user_id == user_id,
            Session.concept_key == review_key(game_id),
            Session.status == "completed",
        )
    )
    done: bool = (await conn.execute(statement)).scalar_one()
    return done


async def _logged(conn: AsyncConnection, user_id: UUID, game_id: UUID) -> bool:
    statement = select(
        exists().where(
            Event.user_id == user_id,
            Event.name == EVENT,
            Event.props["game_id"].astext == str(game_id),
        )
    )
    logged: bool = (await conn.execute(statement)).scalar_one()
    return logged
