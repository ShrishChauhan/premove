"""The Collection route: the card library with the signed-in user's unlocks and ladder steps."""

from collections.abc import Sequence
from datetime import date, datetime
from typing import get_args

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import and_, func, select, update

from premove.auth.dependencies import CurrentUser
from premove.concepts.ladder import GAME_CARDS, reached_steps
from premove.concepts.match import CARD_KEYS
from premove.concepts.rules import rule_arm
from premove.concepts.schemas import (
    CardMoment,
    CardRule,
    CategoryCount,
    ConceptCard,
    ConceptCategory,
    ConceptCollection,
    RuleBody,
)
from premove.concepts.store import rated_held_moments, solve_days
from premove.db.models import Concept, UserConcept
from premove.db.session import Db
from premove.focus.store import start_lead
from premove.focus.templates import receipt_text
from premove.profile.router import LimitedBodyRoute
from premove_chess.themes import puzzle_start

router = APIRouter(route_class=LimitedBodyRoute)

CATEGORIES: tuple[ConceptCategory, ...] = get_args(ConceptCategory.__value__)
"""Category order on the Collection page."""


@router.get("/concepts")
async def get_concepts(user: CurrentUser, db: Db) -> ConceptCollection:
    """Return every card in the library, the user's unlocks and counts per category.

    A card unlocks when the user plays an item that shows it. Endgame has no cards yet,
    so it counts 0 of 0. Each met card carries its ladder step (`concepts.ladder`). Only
    held moments in rated games after the card was met reach the top step. `lead` names the
    card of Today's start moment while the user has under 5 games (design row D24).
    """
    statement = select(
        Concept.key,
        Concept.category,
        Concept.title,
        Concept.summary,
        Concept.example_fen,
        Concept.example_uci,
        UserConcept.first_met_at,
        UserConcept.rule_text,
        UserConcept.rule_saved_at,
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
                    "rule": _rule(row.rule_text, row.rule_saved_at),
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
    lead = await start_lead(db, user.user_id)
    return ConceptCollection(categories=categories, cards=cards, lead=lead)


@router.put(
    "/concepts/{key}/rule",
    responses={
        404: {"description": "The user has not met this card"},
        409: {"description": "This card asks for no rule"},
    },
)
async def put_rule(key: str, body: RuleBody, user: CurrentUser, db: Db) -> CardRule:
    """Save the user's own one-line rule for a met card (design row D17). Never graded.

    The text is one plain line of 1 to 140 characters. A second save replaces the first.

    Raises:
        HTTPException: 404 when the user has not met the card, 409 in the arm with no prompt.
    """
    mine = and_(UserConcept.user_id == user.user_id, UserConcept.concept_key == key)
    if (await db.execute(select(UserConcept.concept_key).where(mine))).first() is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such card")
    if rule_arm(user.user_id, key) != "prompt":
        raise HTTPException(status.HTTP_409_CONFLICT, "This card asks for no rule")
    statement = (
        update(UserConcept)
        .where(mine)
        .values(rule_text=body.text, rule_saved_at=func.now())
        .returning(UserConcept.rule_text, UserConcept.rule_saved_at)
    )
    row = (await db.execute(statement)).one()
    return CardRule(text=row.rule_text, saved_at=row.rule_saved_at)


def _rule(text: str | None, saved_at: datetime | None) -> CardRule | None:
    return CardRule(text=text, saved_at=saved_at) if text and saved_at else None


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
