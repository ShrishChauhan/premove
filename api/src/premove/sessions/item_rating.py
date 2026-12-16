"""Item Elo store (row G8): rate one attempt, moving the user and the item.

The rule is `premove_chess.item_elo`. The user's rating is the game-rating prior plus
`users.elo_offset`, so new games move the prior and keep the learned offset (H1a). An item's
rating is `items.elo`, else its prior. Only the user's first try at an item counts, unskipped
and not a watched example. Solved is `correct`, which the API allows only with no hint.
"""

from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import Attempt, Item, User
from premove.sessions.difficulty import START_RATING
from premove.sessions.schemas import WorkedSent
from premove.sessions.store import rating_median
from premove_chess.item_elo import Rating, expected
from premove_chess.item_elo import update as elo_update


def item_prior(rating: int | None) -> float | None:
    """The item's prior: the puzzle rating, or None for own-game items.

    H3 part 2 adds the Maia-2 chance of the solution here, for own-game items.
    """
    return None if rating is None else float(rating)


def is_rated(skipped: bool, worked: WorkedSent | None) -> bool:
    """A skip and a watched example say nothing about the user's skill."""
    return not skipped and worked != "watched"


async def rate_attempt(
    conn: AsyncConnection, user_id: UUID, item_id: UUID, solved: bool
) -> float | None:
    """Moves the user's and the item's ratings after the user's first attempt at the item.

    Locks the user row, then the item row. One order everywhere, so two users on one puzzle
    cannot deadlock. Call it after the new attempt row is in.

    Returns:
        The predicted success before the update, when the ratings moved. None for an item
        with no prior or a repeat attempt.
    """
    tries = select(func.count()).where(Attempt.user_id == user_id, Attempt.item_id == item_id)
    if (await conn.execute(tries)).scalar_one() != 1:
        return None
    user_row = (
        await conn.execute(
            select(User.elo_offset, User.elo_attempts).where(User.id == user_id).with_for_update()
        )
    ).one()
    item_row = (
        await conn.execute(
            select(Item.rating, Item.elo, Item.elo_attempts)
            .where(Item.id == item_id)
            .with_for_update()
        )
    ).one()
    prior = item_prior(item_row.rating)
    if prior is None:
        return None
    base = await rating_median(conn, user_id)
    base = float(START_RATING) if base is None else base
    before = Rating(base + user_row.elo_offset, user_row.elo_attempts)
    item_before = Rating(prior if item_row.elo is None else item_row.elo, item_row.elo_attempts)
    user, item = elo_update(before, item_before, solved)
    await conn.execute(
        update(User)
        .where(User.id == user_id)
        .values(elo_offset=user.value - base, elo_attempts=user.attempts)
    )
    await conn.execute(
        update(Item).where(Item.id == item_id).values(elo=item.value, elo_attempts=item.attempts)
    )
    return expected(before.value, item_before.value)
