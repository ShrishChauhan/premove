"""Reads of the Monday column (design row D25): the zone, the week's moments and the log.

Kept apart from `focus.store`, because `concepts.store` imports that module. Each function
runs inside the caller's transaction.
"""

from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.concepts.store import rated_games
from premove.db.models import Event, User
from premove.focus.column import COLUMN_EVENT, COLUMN_GAMES, Column, build_column, headline
from premove.focus.receipt import Moment, ReceiptMove, moment
from premove.focus.store import week_moves

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


async def user_zone(conn: AsyncConnection, user_id: UUID) -> str:
    """The user's timezone. It defaults to `Etc/UTC`, so the column needs no setup."""
    zone: str = (await conn.execute(select(User.timezone).where(User.id == user_id))).scalar_one()
    return zone


async def week_column(
    conn: AsyncConnection, user_id: UUID, start: datetime, end: datetime
) -> tuple[Column | None, int, list[Moment]]:
    """The column of the week `[start, end)`, its rated games and their moments.

    Only the newest held moment of earlier rated games is read, and only when the week
    has no held moment.
    """
    moves = await week_moves(conn, user_id, start, end, COLUMN_GAMES)
    games, week = await _rated_moments(conn, user_id, moves)
    earlier = None
    if headline(week) is None:
        older = await week_moves(conn, user_id, EPOCH, start, COLUMN_GAMES, good=True)
        _, found = await _rated_moments(conn, user_id, older)
        earlier = next((held for held in found if held.outcome == "held"), None)
    return build_column(week, games, earlier), games, week


async def column_logged(conn: AsyncConnection, user_id: UUID, day: date) -> bool:
    """Whether the user already has a `monday_column` event on this local Monday."""
    statement = select(
        exists().where(
            Event.user_id == user_id,
            Event.name == COLUMN_EVENT,
            Event.props["day"].astext == day.isoformat(),
        )
    )
    logged: bool = (await conn.execute(statement)).scalar_one()
    return logged


async def _rated_moments(
    conn: AsyncConnection, user_id: UUID, moves: list[ReceiptMove]
) -> tuple[int, list[Moment]]:
    """The rated games among the moves' games, and the certified moments in them."""
    if not moves:
        return 0, []
    rated = await rated_games(conn, user_id, {move.game_id for move in moves})
    found = [moment(move) for move in moves if move.game_id in rated]
    return len(rated), [one for one in found if one is not None]
