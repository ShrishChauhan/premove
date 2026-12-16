"""Response bodies of the concept routes. Names stay unique across modules for OpenAPI."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from premove.concepts.ladder import CardStep
from premove.concepts.rules import clean_rule

type ConceptCategory = Literal["tactics", "middlegame", "endgame", "practical"]
"""The four branches of the Collection. Same values as the `concepts.category` check."""


class CardMoment(BaseModel):
    """A certified held moment of the card in one of the user's rated games."""

    played_at: datetime
    speed: str
    # The receipt line, such as "Move 14. Your knight on f3 was under attack. ...".
    text: str


class CardRule(BaseModel):
    """The user's own one-line rule for a card, and when it was saved (design row D17)."""

    text: str
    saved_at: datetime


class RuleBody(BaseModel):
    """Body of `PUT /concepts/{key}/rule`. The text is cleaned to one plain line."""

    # The raw cap stops huge bodies before cleaning. `clean_rule` caps the result.
    text: str = Field(max_length=1000)

    @field_validator("text")
    @classmethod
    def _one_plain_line(cls, text: str) -> str:
        return clean_rule(text)


class ConceptCard(BaseModel):
    """One card of the library, with the user's unlock."""

    key: str
    category: ConceptCategory
    title: str
    summary: str
    # The example line in SAN, solver first. None for a card with no example position.
    example_san: list[str] | None
    unlocked: bool
    # When a played attempt first unlocked the card. None while it is locked.
    first_met_at: datetime | None
    # The top ladder step (`concepts.ladder`). None while the card is locked.
    step: CardStep | None
    # Every step reached, in ladder order. Seen does not need practised first.
    reached: list[CardStep]
    # Solves of items that show the card, and the local days they fall on.
    solves: int
    solve_days: int
    # The card has a receipt rule, so it can reach the top step.
    game_step: bool
    # Held moments in rated games after the card was met, newest first.
    moments: list[CardMoment]
    # The user's own rule for the card (D17). None until saved.
    rule: CardRule | None = None


class CategoryCount(BaseModel):
    """Unlocked over available cards in one category. Every library card is verified."""

    category: ConceptCategory
    unlocked: int
    available: int


class ConceptCollection(BaseModel):
    """Answer of `GET /concepts`: counts per category, then every card in library order."""

    categories: list[CategoryCount]
    cards: list[ConceptCard]
    # The card of Today's start moment, shown first (design row D24). Null at 5 or more games.
    lead: str | None
