"""Routes for the games list (design row D22): strips of move tiles, seams and opens.

Plan: `plans/d22-game-seams.md`.
"""

from datetime import UTC, date, datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.auth.dependencies import CurrentUser
from premove.db.models import Event, User
from premove.db.session import Db
from premove.games.schemas import GameStrip, LossReviewOffer, MoveTile, StripsAnswer
from premove.games.seam_store import (
    find_seams,
    game_seam_count,
    listed_on,
    own_analyzed_game,
    page_seams,
    strip_page,
)
from premove.games.seams import LISTED_EVENT, OPENED_EVENT, SeamArm, seam_arm, seams_shown
from premove.sessions.loss_review_store import loss_offer
from premove.sessions.store import first_event_day
from premove.settings import Settings, get_settings

router = APIRouter(prefix="/games", tags=["games"])


@router.get(
    "/strips",
    summary="List games with their move tiles and seams",
    description=(
        "Returns the user's newest analyzed games played before `before`, 20 per page, each "
        "with its moves as tiles. A tile names its seam when a later rated game mended it."
    ),
)
async def list_strips(
    user: CurrentUser,
    db: Db,
    settings: Annotated[Settings, Depends(get_settings)],
    before: Annotated[datetime | None, Query()] = None,
) -> StripsAnswer:
    """Find and store new seams on the first page, then return the page.

    Seams are found and stored in both arms. The plain arm sees no seam inside its trial.
    The first page logs `games_listed` once per local day. When its newest game is a loss,
    the first page logs the G13 offer and offers the review in the review arm.
    """
    day = await _local_day(db, user.user_id)
    arm = seam_arm(user.user_id)
    shown = seams_shown(arm, await first_event_day(db, user.user_id, LISTED_EVENT), day)
    if before is None:
        await find_seams(db, user.user_id)
    games = await strip_page(db, user.user_id, before)
    seams = await page_seams(db, user.user_id, [game.id for game in games])
    if before is None and not await listed_on(db, user.user_id, day):
        props = _props(day, arm, shown) | {"games": len(games), "seams": len(seams)}
        await db.execute(insert(Event).values(user_id=user.user_id, name=LISTED_EVENT, props=props))
    review = None
    if before is None and games and games[0].result == "loss":
        newest = games[0].id
        if await loss_offer(db, user.user_id, newest, day, settings.loss_review_enabled):
            review = LossReviewOffer(game_id=newest)
    if not shown:
        return StripsAnswer(shown=False, games=games, seams=[], review=review)
    mended = {(seam.missed.game_id, seam.missed.ply): seam.id for seam in seams}
    return StripsAnswer(
        shown=True, games=[_with_seams(game, mended) for game in games], seams=seams, review=review
    )


@router.post(
    "/{game_id}/open",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Log that the user opened a game",
    description="Logs one open of the user's analyzed game from the games list.",
)
async def open_game(user: CurrentUser, db: Db, game_id: UUID) -> None:
    """Log `game_opened` with the game's age in local days. 404 for another user's game."""
    played = await own_analyzed_game(db, user.user_id, game_id)
    if played is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Game not found")
    zone = await _zone(db, user.user_id)
    day = datetime.now(UTC).astimezone(zone).date()
    arm = seam_arm(user.user_id)
    shown = seams_shown(arm, await first_event_day(db, user.user_id, LISTED_EVENT), day)
    props = _props(day, arm, shown) | {
        "age_days": (day - played.astimezone(zone).date()).days,
        "seams": await game_seam_count(db, user.user_id, game_id),
    }
    await db.execute(insert(Event).values(user_id=user.user_id, name=OPENED_EVENT, props=props))


def _with_seams(game: GameStrip, mended: dict[tuple[UUID, int], UUID]) -> GameStrip:
    tiles = [
        MoveTile(
            ply=tile.ply,
            move_number=tile.move_number,
            san=tile.san,
            seam=mended.get((game.id, tile.ply)),
        )
        for tile in game.tiles
    ]
    return game.model_copy(update={"tiles": tiles})


def _props(day: date, arm: SeamArm, shown: bool) -> dict[str, object]:
    return {"day": day.isoformat(), "arm": arm, "shown": shown}


async def _zone(conn: AsyncConnection, user_id: UUID) -> ZoneInfo:
    return ZoneInfo(
        (await conn.execute(select(User.timezone).where(User.id == user_id))).scalar_one()
    )


async def _local_day(conn: AsyncConnection, user_id: UUID) -> date:
    return datetime.now(UTC).astimezone(await _zone(conn, user_id)).date()
