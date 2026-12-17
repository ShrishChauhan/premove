"""Reads of the transfer proof (row G10): the training start and the two windows of chances.

Each function runs inside the caller's transaction. Every query filters by the caller.
"""

from datetime import date, datetime, time, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import and_, any_, func, select
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.orm import aliased

from premove.concepts.store import rated_games
from premove.db.models import Game, LinkedAccount, MoveAnalysis
from premove.db.models import TrainingSession as Session
from premove.focus.transfer import (
    WINDOW_DAYS,
    WINDOW_GAMES,
    Chance,
    Recap,
    Window,
    build_recap,
    order_flip,
    training_week,
)
from premove.sessions.candidates import CRITICAL_TAG

OPPONENT_ERRORS = ("mistake", "blunder")
"""The opponent's move lost 10 points or more: the H2 opportunity rule."""


async def training_start(conn: AsyncConnection, user_id: UUID) -> date | None:
    """The local day of the user's first completed daily session. None before one."""
    statement = select(func.min(Session.scheduled_for)).where(
        Session.user_id == user_id,
        Session.status == "completed",
        Session.guest_upload_id.is_(None),
        Session.concept_key.is_(None),
    )
    start: date | None = (await conn.execute(statement)).scalar_one()
    return start


async def window(conn: AsyncConnection, user_id: UUID, start: datetime, end: datetime) -> Window:
    """The rated games played in `[start, end)` and the owner's chances in them.

    At most the newest `WINDOW_GAMES` analyzed games count.
    """
    games = (
        select(Game.id)
        .join(LinkedAccount, LinkedAccount.id == Game.linked_account_id)
        .where(
            LinkedAccount.user_id == user_id,
            Game.analyzed_at.is_not(None),
            Game.played_at >= start,
            Game.played_at < end,
        )
        .order_by(Game.played_at.desc(), Game.id)
        .limit(WINDOW_GAMES)
    )
    rated = await rated_games(conn, user_id, set((await conn.execute(games)).scalars()))
    if not rated:
        return Window(0)
    prev = aliased(MoveAnalysis)
    statement = (
        select(
            MoveAnalysis.game_id,
            MoveAnalysis.epd,
            MoveAnalysis.classification,
            MoveAnalysis.lines[0]["pv"].label("pv"),
        )
        .join(Game, Game.id == MoveAnalysis.game_id)
        .join(prev, and_(prev.game_id == MoveAnalysis.game_id, prev.ply == MoveAnalysis.ply - 1))
        .where(
            MoveAnalysis.game_id.in_(rated),
            # Only the owner's moves: the side to move in `epd` is the owner's colour.
            func.split_part(MoveAnalysis.epd, " ", 2) == func.left(Game.color, 1),
            any_(MoveAnalysis.tags) == CRITICAL_TAG,
            prev.classification.in_(OPPONENT_ERRORS),
        )
        .order_by(MoveAnalysis.game_id, MoveAnalysis.ply)
    )
    chances = tuple(
        Chance(row.game_id, row.epd, _line(row.pv), row.classification == "good")
        for row in await conn.execute(statement)
    )
    return Window(len(rated), chances)


async def transfer_recap(
    conn: AsyncConnection, user_id: UUID, timezone: str, day: date
) -> Recap | None:
    """The Monday recap on `day`. None before a completed session or without a chance.

    Before: the 28 days before the start. Since: the start to `day`, at most 28 days.
    """
    start = await training_start(conn, user_id)
    if start is None:
        return None
    zone = ZoneInfo(timezone)
    began = datetime.combine(start, time(), tzinfo=zone)
    monday = datetime.combine(day, time(), tzinfo=zone)
    before = await window(conn, user_id, began - timedelta(days=WINDOW_DAYS), began)
    since_start = max(began, monday - timedelta(days=WINDOW_DAYS))
    after = await window(conn, user_id, since_start, monday)
    return build_recap(training_week(start, day), before, after, order_flip(user_id, day))


def _line(value: Any) -> tuple[str, ...]:
    """An uploaded PV as UCI moves. Empty when malformed."""
    if isinstance(value, list) and all(isinstance(move, str) for move in value):
        return tuple(value)
    return ()
