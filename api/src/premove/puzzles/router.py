"""The coach memory line of an item: `GET /items/{item_id}/memory` (G7)."""

from typing import Any
from uuid import UUID

import chess
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import and_, any_, exists, func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.auth.dependencies import CurrentUser
from premove.concepts.match import THEME_CARDS
from premove.db.models import Concept, Game, Item, LinkedAccount, MoveAnalysis
from premove.db.models import TrainingSession as Session
from premove.db.session import Db
from premove.profile.router import LimitedBodyRoute
from premove.puzzles.memory import MEMORY_GAMES, Miss, memory_line, recurrence
from premove_chess.themes import tag_line

router = APIRouter(tags=["puzzles"], route_class=LimitedBodyRoute)

MISSES = ("mistake", "blunder")
"""Move classifications a recurrence counts."""


class ItemMemory(BaseModel):
    """The coach memory line of an item. None when the user never missed its idea."""

    line: str | None


@router.get("/items/{item_id}/memory", responses={404: {"description": "Not the user's item"}})
async def get_item_memory(item_id: UUID, user: CurrentUser, db: Db) -> ItemMemory:
    """How often the user missed the item's idea in their newest 50 analyzed games.

    The idea is a detector theme of the item's line. A miss is a mistake or blunder whose
    first engine line has the theme. The item's own move does not count.

    Raises:
        HTTPException: 404 unless one of the user's sessions holds the item.
    """
    seed = await _seed(db, user.user_id, item_id)
    if seed is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
    epd, line, origin = seed
    try:
        themes = tag_line(chess.Board(epd), line)
    except ValueError:
        themes = frozenset()
    if not themes:
        return ItemMemory(line=None)
    games, misses = await _misses(db, user.user_id)
    found = recurrence([m for m in misses if (m.game_id, m.ply) != origin], themes)
    if found is None:
        return ItemMemory(line=None)
    # Migrations seed a card for every detector theme.
    title = await db.scalar(select(Concept.title).where(Concept.key == THEME_CARDS[found.theme]))
    return ItemMemory(line=memory_line(str(title), found.count, games, found.last_move))


async def _seed(
    conn: AsyncConnection, user_id: UUID, item_id: UUID
) -> tuple[str, list[str], tuple[UUID | None, int | None]] | None:
    """The item's position and line, and its origin move. None unless the user's item.

    An own-game item uses its move's first engine line, else the stored solution.
    """
    held = exists().where(Session.user_id == user_id, Item.id == any_(Session.item_ids))
    statement = (
        select(
            Item.epd,
            Item.solution_uci,
            Item.origin_game_id,
            Item.origin_ply,
            MoveAnalysis.lines[0]["pv"].label("pv"),
        )
        .outerjoin(
            MoveAnalysis,
            and_(MoveAnalysis.game_id == Item.origin_game_id, MoveAnalysis.ply == Item.origin_ply),
        )
        .where(Item.id == item_id, held)
    )
    row = (await conn.execute(statement)).one_or_none()
    if row is None:
        return None
    line = _line(row.pv) or row.solution_uci
    return row.epd, line, (row.origin_game_id, row.origin_ply)


async def _misses(conn: AsyncConnection, user_id: UUID) -> tuple[int, list[Miss]]:
    """The analyzed game count, at most 50, and the owner's misses in those games.

    Misses come newest game first and the latest ply first. The count is 0 with no miss.
    """
    recent = (
        select(
            Game.id,
            Game.played_at,
            Game.color,
            # Window functions run before LIMIT, so the count sees every analyzed game.
            func.least(func.count().over(), MEMORY_GAMES).label("games"),
        )
        .join(LinkedAccount, LinkedAccount.id == Game.linked_account_id)
        .where(LinkedAccount.user_id == user_id, Game.analyzed_at.is_not(None))
        .order_by(Game.played_at.desc(), Game.id)
        .limit(MEMORY_GAMES)
        .subquery()
    )
    statement = (
        select(
            MoveAnalysis.game_id,
            MoveAnalysis.ply,
            MoveAnalysis.epd,
            MoveAnalysis.lines[0]["pv"].label("pv"),
            recent.c.games,
        )
        .join(recent, recent.c.id == MoveAnalysis.game_id)
        # Only the owner's moves: the side to move in `epd` is the owner's colour.
        .where(
            func.split_part(MoveAnalysis.epd, " ", 2) == func.left(recent.c.color, 1),
            MoveAnalysis.classification.in_(MISSES),
        )
        .order_by(recent.c.played_at.desc(), MoveAnalysis.game_id, MoveAnalysis.ply.desc())
    )
    games, misses = 0, []
    for row in await conn.execute(statement):
        games = row.games
        line = _line(row.pv)
        if line:
            misses.append(Miss(row.game_id, row.ply, row.epd, tuple(line)))
    return games, misses


def _line(value: Any) -> list[str]:
    """An uploaded PV as UCI moves. Empty when malformed."""
    if isinstance(value, list) and all(isinstance(move, str) for move in value):
        return value
    return []
