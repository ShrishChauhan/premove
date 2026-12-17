"""Retest card store (row G9): a first try at an item opens or reviews its themes' cards.

The rules are in `sessions.retests`. A card is one user and one detector theme. Only the
user's first try at an item counts, as for item Elo (row G8), so a D6 or D20 return of the
same board never grades a card. `due_seeds` reads the cards due for a re-test.
"""

from dataclasses import dataclass
from datetime import date
from typing import cast
from uuid import UUID

import chess
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from premove.db.models import Attempt, Item, PuzzleKeys, RetestCard
from premove.sessions.retests import Card, grade, new_card, next_card, seed_keys
from premove_chess.fsrs import AGAIN
from premove_chess.move_tags import Phase
from premove_chess.similarity import Keys
from premove_chess.themes import tag_line

DUE_CARDS = 2
"""Due cards one session reads. The second fills in when the first has no new sibling."""


@dataclass(frozen=True, slots=True)
class DueSeed:
    """A due card's seed item: its position, its puzzle, and its keys narrowed to the theme."""

    theme: str
    epd: str
    puzzle_id: str | None
    keys: Keys


async def due_seeds(conn: AsyncConnection, user_id: UUID, day: date) -> tuple[DueSeed, ...]:
    """The user's cards due on or before `day`, earliest due first, then by theme. One query.

    At most 2. A puzzle seed uses its `puzzle_keys` row. An own-game seed, or a puzzle with no
    keys row yet, gets keys from its position. A seed whose line is not legal is left out.
    """
    statement = (
        select(
            RetestCard.theme,
            Item.epd,
            Item.solution_uci,
            Item.origin_ply,
            Item.puzzle_id,
            PuzzleKeys.themes,
            PuzzleKeys.structures,
            PuzzleKeys.material,
            PuzzleKeys.phase,
        )
        .join(Item, Item.id == RetestCard.seed_item_id)
        .outerjoin(PuzzleKeys, PuzzleKeys.puzzle_id == Item.puzzle_id)
        .where(RetestCard.user_id == user_id, RetestCard.due_on <= day)
        .order_by(RetestCard.due_on, RetestCard.theme)
        .limit(DUE_CARDS)
    )
    seeds = []
    for row in await conn.execute(statement):
        stored = None
        if row.material is not None:
            # The `phase_known` check keeps the phase one of the three names.
            phase = cast(Phase, row.phase)
            stored = Keys(tuple(row.themes), tuple(row.structures), row.material, phase)
        keys = seed_keys(row.theme, row.epd, row.solution_uci, row.origin_ply, stored)
        if keys is not None:
            seeds.append(DueSeed(row.theme, row.epd, row.puzzle_id, keys))
    return tuple(seeds)


async def record_try(
    conn: AsyncConnection,
    user_id: UUID,
    item_id: UUID,
    correct: bool,
    time_ms: int,
    day: date,
    graded: float | None = None,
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
        graded: The stored graded score (c9 PR A). None keeps the time grade.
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
    score = grade(correct, time_ms, row.solution_uci, graded)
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
