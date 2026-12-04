"""Routes for the user's stored games: which still need analysis, and the analysis upload."""

import json
import logging
from datetime import datetime
from typing import Annotated, Any, ClassVar, Literal
from uuid import UUID

import chess
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import func, insert, select, update

from premove.auth.dependencies import CurrentUser
from premove.db.models import Game, LinkedAccount, MoveAnalysis
from premove.db.session import Db
from premove.games.schemas import (
    ENGINE_SHA256,
    AnalysisUpload,
    CpEval,
    Provider,
    UploadFacts,
    UploadResult,
)
from premove.importer.store import PostgresGameStore
from premove.profile.router import LimitedBodyRoute
from premove.sessions.cache import TodayCacheDep
from premove_chess import Game as ChessGame
from premove_chess import parse_chesscom_game, parse_game, time_spent_cs

logger = logging.getLogger(__name__)


class GamesRoute(LimitedBodyRoute):
    """Caps an analysis upload at 512 KB. A 300-ply game with two full lines fits."""

    max_body_bytes: ClassVar[int] = 512 * 1024


router = APIRouter(prefix="/games", tags=["games"], route_class=GamesRoute)

DEFAULT_PENDING = 10
MAX_PENDING = 20


class PendingGame(BaseModel):
    """One stored game that has no analysis yet."""

    id: UUID
    # The account owner's side.
    color: Literal["white", "black"]
    played_at: datetime
    # The site of the game. It names the chess-core parser for `export`.
    provider: Provider
    # The raw game line: a Lichess export line or a Chess.com archive game.
    # The browser parses it with chess-core, as the report does.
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
        select(Game.id, Game.color, Game.played_at, Game.game_key, LinkedAccount.provider)
        .join(LinkedAccount, LinkedAccount.id == Game.linked_account_id)
        .where(Game.analyzed_at.is_(None), LinkedAccount.user_id == user.user_id)
        .order_by(Game.played_at.desc(), Game.id)
        .limit(limit)
    )
    games = result.all()
    exports = await PostgresGameStore(db).get_many([game.game_key for game in games])
    # The sync writes a game and its export together, but a lost export must not fail the list.
    # The game is left out and logged by our id only. The browser asks again after uploads.
    pending: list[PendingGame] = []
    for game in games:
        export = exports.get(game.game_key)
        if export is None:
            logger.warning("Game %s has no stored export. Left out of the pending list.", game.id)
            continue
        pending.append(
            PendingGame(
                id=game.id,
                color=game.color,
                played_at=game.played_at,
                provider=game.provider,
                export=export,
            )
        )
    return pending


@router.post(
    "/{game_id}/analysis",
    status_code=status.HTTP_201_CREATED,
    summary="Store the analysis of one game",
    description=(
        "Stores the browser's engine lines and move facts for the user's moves in one game, "
        "once. The server replays the stored game for position, move and clock."
    ),
    responses={
        200: {"model": UploadResult, "description": "Analyzed before. Nothing stored."},
        404: {"description": "No such game for this user"},
        409: {"description": "Stored game cannot be replayed"},
    },
)
async def upload_analysis(
    game_id: UUID,
    body: AnalysisUpload,
    user: CurrentUser,
    db: Db,
    response: Response,
    cache: TodayCacheDep,
    background: BackgroundTasks,
) -> UploadResult:
    """Store one row per uploaded move, then mark the game analyzed.

    The row lock queues a second upload of the same game. It then sees `analyzed_at` and
    stores nothing. A stored upload drops the cached session after the commit, so the
    next open runs the stale check.

    Raises:
        HTTPException: 404 for a game that is not the user's, 409 when the stored export is
            missing or does not replay, 422 when a move or line does not fit the replay.
    """
    game = (
        await db.execute(
            select(Game.color, Game.game_key, Game.analyzed_at, LinkedAccount.provider)
            .join(LinkedAccount, LinkedAccount.id == Game.linked_account_id)
            .where(Game.id == game_id, LinkedAccount.user_id == user.user_id)
            .with_for_update(of=Game)
        )
    ).one_or_none()
    if game is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Game not found")
    if game.analyzed_at is not None:
        response.status_code = status.HTTP_200_OK
        return UploadResult(game_id=game_id, stored=False, moves=0)

    exports = await PostgresGameStore(db).get_many([game.game_key])
    replay = _replay(exports.get(game.game_key), game.provider)
    if replay is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Stored game cannot be replayed")
    _check_moves(replay, game.color, body)

    rows = _rows(game_id, replay, body)
    # An empty list would make SQLAlchemy insert one row of defaults.
    if rows:
        await db.execute(insert(MoveAnalysis), rows)
    await db.execute(
        update(Game)
        .where(Game.id == game_id)
        .values(analyzed_at=func.now(), engine_sha256=ENGINE_SHA256)
    )
    background.add_task(cache.drop, user.user_id)
    return UploadResult(game_id=game_id, stored=True, moves=len(rows))


def _replay(export: str | None, provider: str) -> ChessGame | None:
    """Parse the stored line with the provider's parser. None when missing, not JSON or skipped."""
    if export is None:
        return None
    parse = parse_chesscom_game if provider == "chesscom" else parse_game
    try:
        parsed = parse(json.loads(export))
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, ChessGame) else None


def _check_moves(replay: ChessGame, color: str, body: AnalysisUpload) -> None:
    """Raise 422 unless each ply is a distinct move of the user and each line starts legally."""
    seen: set[int] = set()
    for move in body.moves:
        if (
            move.ply >= len(replay.moves)
            or move.ply in seen
            or replay.moves[move.ply].color != color
        ):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Ply {move.ply} is not one of your moves in this game",
            )
        seen.add(move.ply)
        board = chess.Board(replay.moves[move.ply].fen_before)
        for line in move.lines:
            # The schema checks the UCI format, so from_uci only fails on a null-like move.
            try:
                legal = board.is_legal(chess.Move.from_uci(line.pv[0]))
            except ValueError:
                legal = False
            if not legal:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    f"Line move {line.pv[0]} is illegal before ply {move.ply}",
                )


def _rows(game_id: UUID, replay: ChessGame, body: AnalysisUpload) -> list[dict[str, Any]]:
    """Build the `move_analysis` rows. Position, move and clock come from the replay."""
    rows: list[dict[str, Any]] = []
    for move in body.moves:
        played = replay.moves[move.ply]
        spent = time_spent_cs(replay, move.ply)
        after = move.eval_after
        rows.append(
            {
                "game_id": game_id,
                "ply": move.ply + 1,
                # EPD: the FEN without the two move counters.
                "epd": " ".join(played.fen_before.split(" ")[:4]),
                "move_uci": played.uci,
                "best_move_uci": move.lines[0].pv[0],
                "eval_cp": after.cp if isinstance(after, CpEval) else None,
                "mate": None if isinstance(after, CpEval) else after.mate,
                "clock_ms": None if played.clock_after_cs is None else played.clock_after_cs * 10,
                "think_ms": None if spent is None else spent * 10,
                "classification": move.facts.error_class,
                "tags": _tags(move.facts),
                "lines": [line.model_dump() for line in move.lines],
            }
        )
    return rows


def _tags(facts: UploadFacts) -> list[str]:
    """One tag string per fact, in a fixed order. `drop` is not stored."""
    tags = [f"phase:{facts.phase}", f"center:{facts.center}"]
    if facts.clock_bucket is not None:
        tags.append(f"clock:{facts.clock_bucket}")
    if facts.criticality is not None:
        tags.append(f"criticality:{facts.criticality}")
    if facts.time_use is not None:
        tags.append(f"time:{facts.time_use}")
    tags.extend(f"motif:{motif}" for motif in facts.motifs)
    if facts.missed_mate:
        tags.append("missed-mate")
    return tags
