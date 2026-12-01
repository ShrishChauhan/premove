"""Response bodies of the concept routes. Names stay unique across modules for OpenAPI."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

type ConceptCategory = Literal["tactics", "middlegame", "endgame", "practical"]
"""The four branches of the Collection. Same values as the `concepts.category` check."""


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


class CategoryCount(BaseModel):
    """Unlocked over available cards in one category. Every library card is verified."""

    category: ConceptCategory
    unlocked: int
    available: int


class ConceptCollection(BaseModel):
    """Answer of `GET /concepts`: counts per category, then every card in library order."""

    categories: list[CategoryCount]
    cards: list[ConceptCard]
