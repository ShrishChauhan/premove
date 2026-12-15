"""The Collection route: the card library with the signed-in user's unlocks and ladder steps."""

from collections.abc import Sequence
from datetime import date, datetime
from typing import get_args

from fastapi import APIRouter
from sqlalchemy import and_, select

from premove.auth.dependencies import CurrentUser
from premove.concepts.ladder import GAME_CARDS, reached_steps
from premove.concepts.match import CARD_KEYS
from premove.concepts.schemas import (
    CardMoment,
    CategoryCount,
    ConceptCard,
    ConceptCategory,
    ConceptCollection,
)
from premove.concepts.store import rated_held_moments, solve_days
from premove.db.models import Concept, UserConcept
from premove.db.session import Db
from premove.focus.templates import receipt_text
from premove_chess.themes import puzzle_start

router = APIRouter()

CATEGORIES: tuple[ConceptCategory, ...] = get_args(ConceptCategory.__value__)
"""Category order on the Collection page."""


@router.get("/concepts")
async def get_concepts(user: CurrentUser, db: Db) -> ConceptCollection:
    """Return every card in the library, the user's unlocks and counts per category.

    A card unlocks when the user plays an item that shows it. Endgame has no cards yet,
    so it counts 0 of 0. Each met card carries its ladder step (`concepts.ladder`). Only
    held moments in rated games after the card was met reach the top step.
    """
    statement = select(
        Concept.key,
        Concept.category,
        Concept.title,
        Concept.summary,
        Concept.example_fen,
        Concept.example_uci,
        UserConcept.first_met_at,
    ).outerjoin(
        UserConcept,
        and_(UserConcept.concept_key == Concept.key, UserConcept.user_id == user.user_id),
    )
    rows = (await db.execute(statement)).all()
    days = await solve_days(db, user.user_id)
    moments = {
        row.key: [
            CardMoment(
                played_at=found.move.played_at, speed=found.move.speed, text=receipt_text(found)
            )
            for found in await rated_held_moments(db, user.user_id, row.first_met_at)
        ]
        for row in rows
        if row.key in GAME_CARDS and row.first_met_at is not None
    }
    cards = sorted(
        (
            # model_validate checks the stored category against the Literal.
            ConceptCard.model_validate(
                {
                    "key": row.key,
                    "category": row.category,
                    "title": row.title,
                    "summary": row.summary,
                    "example_san": _example_san(row.example_fen, row.example_uci),
                    "unlocked": row.first_met_at is not None,
                    "first_met_at": row.first_met_at,
                    **_ladder(row.key, row.first_met_at, days, moments),
                }
            )
            for row in rows
        ),
        key=_library_order,
    )
    categories = [
        CategoryCount(
            category=category,
            unlocked=sum(card.unlocked for card in cards if card.category == category),
            available=sum(card.category == category for card in cards),
        )
        for category in CATEGORIES
    ]
    return ConceptCollection(categories=categories, cards=cards)


def _example_san(fen: str | None, moves: Sequence[str] | None) -> list[str] | None:
    """The example in SAN from the solver's side. The stored line is raw Lichess form."""
    if fen is None or moves is None:
        return None
    board, line = puzzle_start(fen, moves)
    san = []
    for uci in line:
        move = board.parse_uci(uci)
        san.append(board.san(move))
        board.push(move)
    return san


def _library_order(card: ConceptCard) -> tuple[int, int, str]:
    """Category order, then `CARD_KEYS` order. A card that no rule matches goes last."""
    rank = CARD_KEYS.index(card.key) if card.key in CARD_KEYS else len(CARD_KEYS)
    return CATEGORIES.index(card.category), rank, card.key


def _ladder(
    key: str,
    first_met_at: datetime | None,
    days: dict[str, list[date]],
    moments: dict[str, list[CardMoment]],
) -> dict[str, object]:
    """The card's ladder fields of `ConceptCard`."""
    solved = days.get(key, [])
    shown = moments.get(key, [])
    steps = reached_steps(first_met_at is not None, solved, len(shown))
    return {
        "step": steps[-1] if steps else None,
        "reached": steps,
        "solves": len(solved),
        "solve_days": len(set(solved)),
        "game_step": key in GAME_CARDS,
        "moments": shown,
    }
