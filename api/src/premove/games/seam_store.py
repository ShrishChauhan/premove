"""Seam reads and writes (design row D22): find new seams, the strip page, the seams on it.

Each function runs inside the caller's transaction and filters by the caller's user id.
"""

from collections import defaultdict
from datetime import UTC, date, datetime
from uuid import UUID

import chess
from sqlalchemy import RowMapping, exists, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy.orm import aliased

from premove.concepts.store import rated_games
from premove.db.models import Event, Game, GameSeam, LinkedAccount, MoveAnalysis, TrainingSession
from premove.focus.receipt import moment
from premove.focus.store import seam_moves
from premove.focus.templates import receipt_text
from premove.games.schemas import GameStrip, MoveTile, Seam, SeamMoment
from premove.games.seams import LISTED_EVENT, match_repairs

CRACK_GAMES = 100
"""Not yet moments come from this many of the newest analyzed games."""
MEND_GAMES = 20
"""Held moments come from this many of the newest analyzed games after the first session."""
PAGE_GAMES = 20
"""Games per strip page."""

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


async def find_seams(conn: AsyncConnection, user_id: UUID) -> int:
    """Finds new seams and stores them. Returns how many were stored.

    Held moments are read first. Without one that is free to mend, the Not yet read is
    skipped, so most list opens cost one small query.
    """
    since = await _first_session(conn, user_id)
    if since is None:
        return 0
    taken = await _taken(conn, user_id)
    mends = [
        found
        for found in map(moment, await seam_moves(conn, user_id, since, MEND_GAMES, good=True))
        if found is not None
        and found.outcome == "held"
        and (found.move.game_id, found.move.ply) not in taken
    ]
    if not mends:
        return 0
    rated = await rated_games(conn, user_id, {found.move.game_id for found in mends})
    if not rated:
        return 0
    old = await seam_moves(conn, user_id, _EPOCH, CRACK_GAMES, good=False)
    cracks = [found for found in map(moment, old) if found is not None]
    repairs = match_repairs(cracks, mends, rated, since, taken)
    if not repairs:
        return 0
    rows = [
        {
            "user_id": user_id,
            "missed_game_id": repair.missed.move.game_id,
            "missed_ply": repair.missed.move.ply,
            "held_game_id": repair.held.move.game_id,
            "held_ply": repair.held.move.ply,
            "piece": repair.piece,
            "missed_text": receipt_text(repair.missed),
            "held_text": receipt_text(repair.held),
        }
        for repair in repairs
    ]
    # A parallel open may store the same pair first. Its row wins.
    stored = await conn.execute(
        pg_insert(GameSeam).values(rows).on_conflict_do_nothing().returning(GameSeam.id)
    )
    return len(stored.all())


async def strip_page(
    conn: AsyncConnection, user_id: UUID, before: datetime | None
) -> list[GameStrip]:
    """The newest analyzed games played before `before`, each with its owner moves as tiles."""
    statement = (
        select(Game.id, Game.played_at, Game.speed, Game.color, Game.result)
        .join(LinkedAccount, LinkedAccount.id == Game.linked_account_id)
        .where(LinkedAccount.user_id == user_id, Game.analyzed_at.is_not(None))
        .order_by(Game.played_at.desc(), Game.id)
        .limit(PAGE_GAMES)
    )
    if before is not None:
        statement = statement.where(Game.played_at < before)
    games = (await conn.execute(statement)).all()
    if not games:
        return []
    colors = {game.id: game.color for game in games}
    moves = await conn.execute(
        select(MoveAnalysis.game_id, MoveAnalysis.ply, MoveAnalysis.epd, MoveAnalysis.move_uci)
        .where(MoveAnalysis.game_id.in_(colors))
        .order_by(MoveAnalysis.game_id, MoveAnalysis.ply)
    )
    tiles: dict[UUID, list[MoveTile]] = defaultdict(list)
    for row in moves:
        board = chess.Board(row.epd)
        # Only the owner's moves: the side to move in `epd` is the owner's colour.
        if (board.turn == chess.WHITE) != (colors[row.game_id] == "white"):
            continue
        san = board.san(chess.Move.from_uci(row.move_uci))
        tiles[row.game_id].append(
            MoveTile(ply=row.ply, move_number=(row.ply + 1) // 2, san=san, seam=None)
        )
    return [
        GameStrip(
            id=game.id,
            played_at=game.played_at,
            speed=game.speed,
            color=game.color,
            result=game.result,
            tiles=tiles[game.id],
        )
        for game in games
    ]


async def page_seams(conn: AsyncConnection, user_id: UUID, game_ids: list[UUID]) -> list[Seam]:
    """The stored seams whose Not yet move is in one of `game_ids`, oldest Not yet first."""
    if not game_ids:
        return []
    missed_game, held_game = aliased(Game), aliased(Game)
    missed_move, held_move = aliased(MoveAnalysis), aliased(MoveAnalysis)
    statement = (
        select(
            GameSeam.id,
            GameSeam.piece,
            GameSeam.missed_text,
            GameSeam.held_text,
            missed_game.id.label("missed_game_id"),
            missed_game.played_at.label("missed_played_at"),
            missed_game.speed.label("missed_speed"),
            missed_move.ply.label("missed_ply"),
            missed_move.epd.label("missed_epd"),
            missed_move.move_uci.label("missed_move_uci"),
            held_game.id.label("held_game_id"),
            held_game.played_at.label("held_played_at"),
            held_game.speed.label("held_speed"),
            held_move.ply.label("held_ply"),
            held_move.epd.label("held_epd"),
            held_move.move_uci.label("held_move_uci"),
        )
        .join(missed_game, missed_game.id == GameSeam.missed_game_id)
        .join(held_game, held_game.id == GameSeam.held_game_id)
        .join(
            missed_move,
            (missed_move.game_id == GameSeam.missed_game_id)
            & (missed_move.ply == GameSeam.missed_ply),
        )
        .join(
            held_move,
            (held_move.game_id == GameSeam.held_game_id) & (held_move.ply == GameSeam.held_ply),
        )
        .where(GameSeam.user_id == user_id, GameSeam.missed_game_id.in_(game_ids))
        .order_by(missed_game.played_at, GameSeam.missed_ply)
    )
    seams = []
    for row in await conn.execute(statement):
        seams.append(
            Seam(
                id=row.id,
                piece=row.piece,
                missed=_side(row._mapping, "missed"),
                held=_side(row._mapping, "held"),
            )
        )
    return seams


async def game_seam_count(conn: AsyncConnection, user_id: UUID, game_id: UUID) -> int:
    """How many stored seams mend a Not yet move of this game."""
    statement = select(func.count()).where(
        GameSeam.user_id == user_id, GameSeam.missed_game_id == game_id
    )
    count: int = (await conn.execute(statement)).scalar_one()
    return count


async def own_analyzed_game(conn: AsyncConnection, user_id: UUID, game_id: UUID) -> datetime | None:
    """When the user's analyzed game was played, or None when it is not theirs or not analyzed."""
    statement = (
        select(Game.played_at)
        .join(LinkedAccount, LinkedAccount.id == Game.linked_account_id)
        .where(
            Game.id == game_id,
            LinkedAccount.user_id == user_id,
            Game.analyzed_at.is_not(None),
        )
    )
    played: datetime | None = (await conn.execute(statement)).scalar_one_or_none()
    return played


async def listed_on(conn: AsyncConnection, user_id: UUID, day: date) -> bool:
    """Whether the user already has a `games_listed` event on this local day."""
    statement = select(
        exists().where(
            Event.user_id == user_id,
            Event.name == LISTED_EVENT,
            Event.props["day"].astext == day.isoformat(),
        )
    )
    listed: bool = (await conn.execute(statement)).scalar_one()
    return listed


async def _first_session(conn: AsyncConnection, user_id: UUID) -> datetime | None:
    statement = select(func.min(TrainingSession.completed_at)).where(
        TrainingSession.user_id == user_id, TrainingSession.status == "completed"
    )
    first: datetime | None = (await conn.execute(statement)).scalar_one()
    return first


async def _taken(conn: AsyncConnection, user_id: UUID) -> set[tuple[UUID, int]]:
    """`(game_id, ply)` of every move already in one of the user's seams."""
    rows = await conn.execute(
        select(
            GameSeam.missed_game_id, GameSeam.missed_ply, GameSeam.held_game_id, GameSeam.held_ply
        ).where(GameSeam.user_id == user_id)
    )
    taken: set[tuple[UUID, int]] = set()
    for row in rows:
        taken.add((row.missed_game_id, row.missed_ply))
        taken.add((row.held_game_id, row.held_ply))
    return taken


def _side(row: RowMapping, side: str) -> SeamMoment:
    board = chess.Board(row[f"{side}_epd"])
    board.push(chess.Move.from_uci(row[f"{side}_move_uci"]))
    ply: int = row[f"{side}_ply"]
    return SeamMoment(
        game_id=row[f"{side}_game_id"],
        played_at=row[f"{side}_played_at"],
        speed=row[f"{side}_speed"],
        ply=ply,
        move_number=(ply + 1) // 2,
        move_uci=row[f"{side}_move_uci"],
        fen=board.fen(),
        text=row[f"{side}_text"],
    )
