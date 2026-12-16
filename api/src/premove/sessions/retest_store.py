"""Retest card store (row G9): a first try at an item opens or reviews its themes' cards.

The rules are in `sessions.retests`. A card is one user and one detector theme. Only the
user's first try at an item counts, as for item Elo (row G8), so a D6 or D20 return of the
same board never grades a card.
"""

from datetime import date
from uuid import UUID

import chess
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import Attempt, Item, RetestCard
from premove.sessions.retests import Card, grade, new_card, next_card
from premove_chess.fsrs import AGAIN
from premove_chess.themes import tag_line


async def record_try(
    conn: AsyncConnection, user_id: UUID, item_id: UUID, correct: bool, time_ms: int, day: date
) -> None:
    """Opens or reviews the cards of the item's detector themes. Call it after the attempt row.

    A miss opens a card for each theme with none and moves the seed of each reviewed card to
    this item. A solve reviews existing cards only. Cards lock after the G8 user and item rows.

    Args:
        conn: A connection in a transaction.
        user_id: The user.
        item_id: The attempted item.
        correct: Whether the try solved it. A hinted solve arrives as a miss.
        time_ms: The item clock.
        day: The session's local day.
    """
    tries = select(func.count()).where(Attempt.user_id == user_id, Attempt.item_id == item_id)
    if (await conn.execute(tries)).scalar_one() != 1:
        return
    row = (await conn.execute(select(Item.epd, Item.solution_uci).where(Item.id == item_id))).one()
    try:
        themes = sorted(tag_line(chess.Board(row.epd), row.solution_uci))
    except ValueError:
        return
    if not themes:
        return
    held = select(RetestCard).where(RetestCard.user_id == user_id, RetestCard.theme.in_(themes))
    current = {
        card.theme: Card(
            card.stability,
            card.difficulty,
            card.reviews,
            card.lapses,
            card.reviewed_on,
            card.due_on,
        )
        for card in await conn.execute(held.order_by(RetestCard.theme).with_for_update())
    }
    score = grade(correct, time_ms, row.solution_uci)
    for theme in themes:
        card = current.get(theme)
        if card is None and score != AGAIN:
            continue
        after = new_card(day) if card is None else next_card(card, score, day)
        values = {
            "stability": after.stability,
            "difficulty": after.difficulty,
            "reviews": after.reviews,
            "lapses": after.lapses,
            "reviewed_on": after.reviewed_on,
            "due_on": after.due_on,
        }
        seed = {"seed_item_id": item_id} if score == AGAIN else {}
        statement = insert(RetestCard).values(
            user_id=user_id, theme=theme, seed_item_id=item_id, **values
        )
        await conn.execute(
            statement.on_conflict_do_update(
                index_elements=[RetestCard.user_id, RetestCard.theme], set_=values | seed
            )
        )
